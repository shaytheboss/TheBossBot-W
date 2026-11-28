"""Intraday opportunity detector — same-day markets, hours-scale horizon.

Fully parallel to (and isolated from) the daily detector:
- reads the same signals via SignalAggregator (read-only reuse)
- writes ONLY to intraday_opportunities
- own thresholds (settings.intraday_*), own dedup state, own alerts

See INTRADAY.md for the strategy.
"""
import logging
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

import pytz
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func as sqlfunc

from app.analyzers.signal_aggregator import SignalAggregator
from app.collectors.polymarket_collector import PolymarketCollector
from app.config import settings
from app.intraday.estimator import (
    DEFAULT_PARAMS,
    IntradayParams,
    estimate_intraday,
    local_decimal_hour,
)
from app.models.city import City
from app.models.market import Market, MarketOutcome
from app.models.metar import MetarObservation, routine_only
from app.models.intraday import IntradayOpportunity
from app.utils.units import resolve_bucket_unit

logger = logging.getLogger(__name__)

aggregator = SignalAggregator()
_poly_col = PolymarketCollector()

# Forecast blend weights: HRRR is the best 0-18h US model, NWS updates hourly.
# Wunderground is deliberately ABSENT: for a same-day market its scraped
# "high" is the observed-so-far maximum (the history page), not a forecast of
# the final high — blending it in dragged the expected final max down toward
# the current running max. It feeds the model via official_running_max instead.
_BLEND_WEIGHTS = {
    "hrrr_forecast": 2.0,
    "nws_forecast": 1.5,
    "gfs_forecast": 1.25,
    "ecmwf_forecast": 1.25,
    "icon_forecast": 1.0,
    "tomorrowio_forecast": 1.0,
    "meteosource_forecast": 1.0,
}

# Re-alert (no new DB record) when certainty moved >= 2pp since the last
# alert AND at least REALERT_COOLDOWN_MIN minutes have passed. The 1pp /
# no-cooldown version produced three updates in 30 minutes from pure sigma
# time-decay drift (Guangzhou 93→94→96) — mechanical, not actionable.
REALERT_CONF_DELTA = 0.02
REALERT_COOLDOWN_MIN = 15.0
_realert_date: Optional[date] = None
# (outcome_id, side) -> (certainty, sent_at_utc)
_last_alerted: dict[tuple, tuple] = {}

# ── Basket strategy ───────────────────────────────────────────────────────────
# A basket is profitable when buying NO across N buckets of the same market
# returns net EV > 0. Exactly one YES can win, so at least N-1 NOs pay out.
# Net EV per share = (N-1)/N - avg_entry_cost. Minimum 3 legs required.
BASKET_MIN_BUCKETS = 3


# Wunderground observed-max floor: WU's history page for today shows the
# OFFICIAL daily high so far — the number Polymarket actually resolves on.
# METAR (different sampling, rounding) can lag it by 1-2°F, which is exactly
# the kind of error that locks/kills a bucket without us noticing.
WU_MAX_STALE_MINUTES = 90.0       # ignore WU readings older than this
WU_MAX_DISCREPANCY_F = 4.0        # WU way above METAR ⇒ probably scraped a forecast row

# ── Intraday cluster early-warning ──────────────────────────────────────────
# When a city in a geographic cluster is already running above its NWP forecast,
# that's evidence of a regional regime (heat wave, marine layer dissipation)
# that the NWP hasn't captured. Sister cities in the same cluster get a bias
# boost so they don't fire overconfident NO bets on buckets that are now reachable.
#
# Cluster membership: keep to cities that share the same synoptic regime.
# Only the intraday engine uses this (daily bias is handled by EWMA in
# bias_estimator). The surprise is discounted (0.4×) and capped at 2°F to
# avoid overcorrecting on a single noisy observation.
_INTRADAY_CLUSTERS: dict[str, frozenset] = {
    "europe": frozenset({
        "Paris", "London", "Munich", "Madrid", "Amsterdam",
        "Berlin", "Rome", "Vienna", "Brussels", "Lisbon",
    }),
    "east_asia": frozenset({
        "Tokyo", "Seoul", "Hong Kong", "Taipei", "Shanghai",
        "Beijing", "Chengdu", "Guangzhou",
    }),
    "us_south": frozenset({"Houston", "Dallas", "Austin", "Atlanta", "Miami"}),
    "us_west":  frozenset({"San Francisco", "Seattle", "Los Angeles", "Portland"}),
}
CLUSTER_WARN_THRESHOLD_F = 2.0    # how much above NWP forecast triggers the signal
CLUSTER_BOOST_FRACTION = 0.4      # fraction of excess to add as bias boost to sisters
CLUSTER_BOOST_MAX_F = 2.0         # cap to avoid overcorrection

# (cluster_name) → (date, excess_f, triggering_city)
_cluster_warmth_today: dict[str, tuple] = {}


def _city_cluster(city_name: str) -> Optional[str]:
    for cluster, members in _INTRADAY_CLUSTERS.items():
        if city_name in members:
            return cluster
    return None


def official_running_max(
    metar_max_f: Optional[float],
    wu_high_f: Optional[float],
    wu_age_minutes: Optional[float],
) -> tuple[Optional[float], str, bool]:
    """Resolution-source-aware running max.

    Returns (official_max, source, wu_suspect). The official max is the higher
    of the METAR running max and Wunderground's observed-so-far high — WU is
    the station Polymarket resolves on, so when it reads higher the METAR
    number is simply behind reality. A WU value far above METAR (more than
    WU_MAX_DISCREPANCY_F) is treated as suspect (the scraper may have caught a
    forecast row instead of an observation) and NOT used, only flagged.
    """
    if metar_max_f is None:
        return None, "none", False
    if wu_high_f is None:
        return metar_max_f, "metar", False
    if wu_age_minutes is not None and wu_age_minutes > WU_MAX_STALE_MINUTES:
        return metar_max_f, "metar", False
    wu = float(wu_high_f)
    if wu > metar_max_f + WU_MAX_DISCREPANCY_F:
        return metar_max_f, "metar", True   # WU suspect — surface but don't trust
    if metar_max_f > wu + WU_MAX_DISCREPANCY_F:
        # METAR spike: one bad obs drove the max well above the WU station.
        # Polymarket resolves on WU, so use WU as the official source.
        return wu, "wunderground_spike_guard", True
    if wu > metar_max_f:
        return wu, "wunderground", False
    return metar_max_f, "metar", False


def _reset_realert_if_new_day() -> None:
    global _realert_date
    today = date.today()
    if _realert_date != today:
        _realert_date = today
        _last_alerted.clear()


def _params_from_settings() -> IntradayParams:
    return IntradayParams(
        start_hour=float(getattr(settings, "intraday_start_hour_local", 10.0)),
        peak_start_hour=float(getattr(settings, "intraday_peak_start_hour", 14.0)),
        peak_end_hour=float(getattr(settings, "intraday_peak_end_hour", 17.0)),
    )


def corrected_forecast_values(signals: dict) -> dict[str, float]:
    """Per-source bias-corrected forecast highs for the blend sources.

    The same airport warm-bias correction the daily estimator applies: METAR
    daily highs run warmer than gridded NWP (tarmac + urban heat island), and
    the intraday model compares these directly against the METAR running max
    — so the forecasts must live on the METAR scale.
    """
    from app.analyzers.probability_estimator import _source_bias
    station_bias = signals.get("station_bias") or {}
    out: dict[str, float] = {}
    for key in _BLEND_WEIGHTS:
        val = (signals.get(key) or {}).get("predicted_high_f")
        if val is not None:
            out[key] = float(val) + _source_bias(station_bias, key)
    return out


def blended_forecast_high(signals: dict) -> Optional[float]:
    """ממוצע משוקלל של תחזיות-השיא המתוקנות של היום.

    המשקל של כל מודל = משקל הבסיס (HRRR הכי טוב ל-0-18 שעות וכו')
    כפול משקל הכישרון הפר-עירוני מהמאגר המנוהל (model_skill):
    מודל שמוכיח שוב ושוב שהוא צודק בעיר הזו מקבל יותר השפעה על
    הצפי, ומודל שטועה — פחות. בלי רשומת כישרון: ניטרלי (1.0).
    """
    vals = corrected_forecast_values(signals)
    if not vals:
        return None
    skill: dict = signals.get("model_weights") or {}
    eff_w = {k: _BLEND_WEIGHTS[k] * float(skill.get(k, 1.0)) for k in vals}
    total_w = sum(eff_w.values())
    if total_w <= 0:
        return None
    return sum(eff_w[k] * v for k, v in vals.items()) / total_w


def forecast_spread(signals: dict) -> Optional[float]:
    """Max-min spread (°F) of the bias-corrected blend sources; None if <2."""
    vals = list(corrected_forecast_values(signals).values())
    if len(vals) < 2:
        return None
    return max(vals) - min(vals)


def observed_readings(signals: dict, now_utc: datetime) -> Optional[dict]:
    """What the intraday estimate starts from: the official running max and
    the METAR readings. None when there is no METAR max yet today.

    Shared by the detector and the shadow study (app/shadow/estimate.py), so
    the study records the number the detector computes, not a lookalike.
    """
    metar_max = signals.get("metar_today_max_f")
    if metar_max is None:
        return None
    metar_max = float(metar_max)

    # OFFICIAL running max: Polymarket resolves on the Wunderground station,
    # whose observed-so-far high can run 1-2°F above METAR. Using METAR alone
    # underestimated the floor (real incident: WU history showed 74°F while
    # METAR said 73.0°F — the model called a bucket "expected final 73.0").
    wu_fc = signals.get("wunderground_forecast") or {}
    wu_high = wu_fc.get("predicted_high_f")
    wu_age_min: Optional[float] = None
    if wu_fc.get("retrieved_at"):
        try:
            wu_ts = datetime.fromisoformat(str(wu_fc["retrieved_at"]))
            if wu_ts.tzinfo is None:
                wu_ts = wu_ts.replace(tzinfo=timezone.utc)
            wu_age_min = (now_utc - wu_ts).total_seconds() / 60.0
        except (ValueError, TypeError):
            pass
    running_max, max_source, wu_suspect = official_running_max(
        metar_max, wu_high, wu_age_min
    )
    current_temp = (signals.get("primary_metar") or {}).get("temperature_f")
    return {
        "metar_max": metar_max,
        "wu_high": wu_high,
        "running_max": running_max,
        "max_source": max_source,
        "wu_suspect": wu_suspect,
        # A yes_impossible lock is trustworthy only when WU (the Polymarket
        # resolution source) directly confirmed the running max. METAR can
        # run 2-4°F above WU causing false locks (Seoul/HK/Dallas incidents).
        "wu_confirmed": max_source == "wunderground",
        "current_temp": float(current_temp) if current_temp is not None else None,
    }


def cluster_boost_for(city_name: str) -> tuple[float, str]:
    """The bias boost from a sister city's warming surprise today (read-only;
    the detector registers surprises, this only reads them). (0.0, "") when
    none applies — a city never boosts itself."""
    cluster = _city_cluster(city_name)
    existing_warmth = _cluster_warmth_today.get(cluster) if cluster else None
    if existing_warmth is None:
        return 0.0, ""
    warmth_date, warmth_excess, warmth_city = existing_warmth
    if warmth_date != date.today() or warmth_city == city_name:
        return 0.0, ""
    boost = min(warmth_excess * CLUSTER_BOOST_FRACTION, CLUSTER_BOOST_MAX_F)
    note = (
        f"cluster {cluster!r}: {warmth_city} running +{warmth_excess:.1f}°F "
        f"above forecast → bias +{boost:.1f}°F"
    )
    return boost, note


def apply_cluster_boost(signals: dict, boost: float, note: str) -> None:
    """Raise the station bias in `signals` by `boost`. Replaces the
    station_bias dict rather than editing it, so a shallow copy of signals
    leaves the original untouched."""
    station_bias = signals.get("station_bias") or {}
    existing_bias = float(station_bias.get("bias_f") or 1.5)
    signals["station_bias"] = {
        **station_bias,
        "bias_f": round(existing_bias + boost, 2),
        "notes": ((station_bias.get("notes") or "") + f"; ⚠️ {note}").lstrip("; "),
    }


async def _minutes_since_running_max(
    db: AsyncSession, icao: str, tz, now_utc: datetime
) -> Optional[float]:
    """Minutes since the observation that set today's (local-day) running max."""
    local_midnight = now_utc.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    day_start = local_midnight.astimezone(timezone.utc)
    max_q = await db.execute(
        select(sqlfunc.max(MetarObservation.temperature_f)).where(
            MetarObservation.icao == icao,
            MetarObservation.observed_at >= day_start,
            MetarObservation.observed_at <= now_utc,
            routine_only(),
        )
    )
    max_temp = max_q.scalar_one_or_none()
    if max_temp is None:
        return None
    ts_q = await db.execute(
        select(sqlfunc.min(MetarObservation.observed_at)).where(
            MetarObservation.icao == icao,
            MetarObservation.observed_at >= day_start,
            MetarObservation.temperature_f == max_temp,
            routine_only(),
        )
    )
    max_ts = ts_q.scalar_one_or_none()
    if max_ts is None:
        return None
    if max_ts.tzinfo is None:
        max_ts = max_ts.replace(tzinfo=timezone.utc)
    return (now_utc - max_ts).total_seconds() / 60.0


async def _has_intraday_today(db: AsyncSession, outcome_id: int, side: str, tz) -> bool:
    """One record per (outcome, side) per CITY-LOCAL day.

    Must use the city's local midnight, not UTC: UTC midnight falls in the
    late afternoon for US cities, so a UTC window would reset mid-session and
    allow a duplicate record (and duplicate virtual buy) the same local day.
    """
    now_utc = datetime.now(timezone.utc)
    local_midnight = now_utc.astimezone(tz).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    day_start = local_midnight.astimezone(timezone.utc)
    q = await db.execute(
        select(IntradayOpportunity.id).where(
            IntradayOpportunity.outcome_id == outcome_id,
            IntradayOpportunity.side == side,
            IntradayOpportunity.detected_at >= day_start,
        ).limit(1)
    )
    return q.scalar_one_or_none() is not None


async def _has_open_opposite_intraday(
    db: AsyncSession, outcome_id: int, side: str
) -> bool:
    """True if an OPEN virtual position exists on the OPPOSITE side of this
    same outcome.

    Holding both YES and NO on the identical bucket is a guaranteed loss: one
    side always wins and the other always loses, and you paid both entry costs
    (London 15/6: 21°C NO @ 60¢ + 21°C YES @ 74¢ = $1.34 to get back $1.00).
    This happens when the model flips sides on a bucket as the temperature
    evolves — the per-side dedup (_has_intraday_today) doesn't catch it because
    the opposite side has no record yet. We keep the contradictory alert (data)
    but never open the contradictory virtual buy.
    """
    opposite = "YES" if side == "NO" else "NO"
    q = await db.execute(
        select(IntradayOpportunity.id).where(
            IntradayOpportunity.outcome_id == outcome_id,
            IntradayOpportunity.side == opposite,
            IntradayOpportunity.virtual_status == "open",
        ).limit(1)
    )
    return q.scalar_one_or_none() is not None


def _realert_due(
    outcome_id: int, side: str, certainty: float,
    now_utc: Optional[datetime] = None,
) -> tuple[bool, Optional[str]]:
    now = now_utc or datetime.now(timezone.utc)
    key = (outcome_id, side)
    last = _last_alerted.get(key)
    if last is None:
        _last_alerted[key] = (certainty, now)
        return True, None
    last_cert, last_ts = last
    delta = certainty - last_cert
    if abs(delta) < REALERT_CONF_DELTA - 1e-9:
        return False, None
    if (now - last_ts).total_seconds() < REALERT_COOLDOWN_MIN * 60.0:
        # Material move but too soon after the previous update — wait. The
        # baseline is NOT advanced, so a sustained move still alerts after
        # the cooldown instead of being silently absorbed.
        return False, None
    _last_alerted[key] = (certainty, now)
    arrow = "↑" if delta > 0 else "↓"
    return True, f"certainty {arrow}{abs(round(delta * 100))}pp"


async def _evaluate_basket(
    db: AsyncSession,
    market: Market,
    city: City,
    market_opps: List[tuple],
) -> Optional[dict]:
    """Check if the new NO buys for this market form a net-positive basket.

    A basket is profitable when buying NO across N buckets yields net EV > 0:
      net EV/share = (N-1)/N - avg_entry_cost > 0

    Only open virtual buys (side=NO) created this scan cycle count. Returns a
    basket summary dict if conditions are met and basket_id was committed to DB,
    None otherwise.
    """
    no_buys = [
        (opp, label) for opp, label in market_opps
        if opp.side == "NO" and opp.virtual_status == "open"
    ]
    n = len(no_buys)
    if n < BASKET_MIN_BUCKETS:
        return None

    avg_entry = sum(o.virtual_entry_price for o, _ in no_buys) / n
    ev_per_share = (n - 1) / n - avg_entry
    if ev_per_share <= 0:
        return None

    basket_id = (
        f"bkt_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{market.id}"
    )
    shares_per_leg = no_buys[0][0].virtual_shares or 0
    total_cost = sum(o.virtual_cost or 0 for o, _ in no_buys)
    expected_payout = (n - 1) * shares_per_leg * 1.0  # N-1 legs win
    net_pnl = expected_payout - total_cost

    for opp, _ in no_buys:
        opp.basket_id = basket_id
    await db.commit()

    logger.info(
        "Basket detected for %s market %s: %d NO legs, avg entry %.3f, "
        "net EV/share %.3f, basket_id=%s",
        city.name, market.id, n, avg_entry, ev_per_share, basket_id,
    )

    return {
        "city_name": city.name,
        "market_id": market.id,
        "market_external_id": market.external_id,
        "basket_id": basket_id,
        "n_legs": n,
        "buckets": [label for _, label in no_buys],
        "avg_entry_cost": round(avg_entry, 4),
        "total_cost": round(total_cost, 2),
        "shares_per_leg": shares_per_leg,
        "expected_payout": round(expected_payout, 2),
        "net_pnl_if_one_wins": round(net_pnl, 2),
        "ev_per_share": round(ev_per_share, 4),
        "legs": [
            {"outcome_id": o.outcome_id, "bucket": label, "entry": o.virtual_entry_price}
            for o, label in no_buys
        ],
    }


async def detect_intraday(
    db: AsyncSession,
) -> tuple[List[IntradayOpportunity], List[dict], List[dict]]:
    """Scan same-day markets. Returns (new_opportunities, realert_dicts, basket_summaries).

    New opportunities get a full ⚡ alert and a DB record; realerts are
    lightweight updates on already-recorded signals (no new record, so the
    stats stay one-row-per-position). Basket summaries describe multi-bucket
    NO plays where net EV > 0 — they trigger a separate basket alert.
    """
    if not bool(getattr(settings, "intraday_enabled", True)):
        return [], [], []

    params = _params_from_settings()
    _reset_realert_if_new_day()

    alert_thresh = float(getattr(settings, "intraday_min_certainty_alert", 0.90))
    buy_thresh = max(alert_thresh, float(getattr(settings, "intraday_min_certainty_buy", 0.94)))
    min_edge = float(getattr(settings, "intraday_min_edge", 0.05))
    max_edge = float(getattr(settings, "intraday_max_edge", 0.40))
    max_spread = float(getattr(settings, "intraday_max_book_spread", 0.10))
    shares = int(getattr(settings, "intraday_shares_per_buy", 5))

    now_utc = datetime.now(timezone.utc)
    found: List[IntradayOpportunity] = []
    realerts: List[dict] = []
    baskets: List[dict] = []

    # Same-day is the CITY's local day; the UTC window [-1, +1] covers all zones.
    result = await db.execute(
        select(Market).where(
            Market.resolved == False,
            Market.event_date >= date.today() - timedelta(days=1),
            Market.event_date <= date.today() + timedelta(days=1),
        )
    )
    markets: List[Market] = result.scalars().all()

    for market in markets:
        city_result = await db.execute(select(City).where(City.id == market.city_id))
        city: Optional[City] = city_result.scalar_one_or_none()
        if not city or not city.active:
            continue
        if not bool(getattr(city, "intraday_enabled", True)):
            continue

        try:
            tz = pytz.timezone(city.timezone) if city.timezone else pytz.utc
        except Exception:
            tz = pytz.utc

        if market.event_date != now_utc.astimezone(tz).date():
            continue  # not the city's local today

        loc_hour = local_decimal_hour(now_utc, tz)
        if loc_hour < params.start_hour:
            continue  # morning: the daily bot is the right tool

        outcomes_result = await db.execute(
            select(MarketOutcome).where(MarketOutcome.market_id == market.id)
        )
        outcomes: List[MarketOutcome] = outcomes_result.scalars().all()
        if not outcomes:
            continue

        minutes_since_max = await _minutes_since_running_max(
            db, city.primary_icao, tz, now_utc
        )

        # Collect (opp, bucket_label) pairs for basket detection after this market.
        market_opps: List[tuple] = []
        for outcome in outcomes:
            try:
                opp, realert = await _evaluate_intraday_outcome(
                    db=db, city=city, market=market, outcome=outcome,
                    tz=tz, loc_hour=loc_hour, minutes_since_max=minutes_since_max,
                    params=params, alert_thresh=alert_thresh, buy_thresh=buy_thresh,
                    min_edge=min_edge, max_edge=max_edge, max_spread=max_spread,
                    shares=shares,
                )
                if opp is not None:
                    found.append(opp)
                    market_opps.append((opp, outcome.bucket_label))
                if realert is not None:
                    realerts.append(realert)
            except Exception as e:
                logger.error(
                    f"Intraday evaluation failed for outcome {outcome.id}: {e}",
                    exc_info=True,
                )

        # Basket strategy: check if new NO buys in this market form a net-positive basket.
        try:
            basket = await _evaluate_basket(db, market, city, market_opps)
            if basket is not None:
                baskets.append(basket)
        except Exception as e:
            logger.error(f"Basket evaluation failed for market {market.id}: {e}", exc_info=True)

    return found, realerts, baskets


async def _evaluate_intraday_outcome(
    db: AsyncSession,
    city: City,
    market: Market,
    outcome: MarketOutcome,
    tz,
    loc_hour: float,
    minutes_since_max: Optional[float],
    params: IntradayParams,
    alert_thresh: float,
    buy_thresh: float,
    min_edge: float,
    max_edge: float,
    max_spread: float,
    shares: int,
) -> tuple[Optional[IntradayOpportunity], Optional[dict]]:
    signals = await aggregator.aggregate(
        db=db,
        city_id=city.id,
        primary_icao=city.primary_icao,
        reference_icao=city.reference_icao,
        outcome=outcome,
        forecast_date=market.event_date,
        city_lat=float(city.nws_lat) if city.nws_lat is not None else None,
        city_lon=float(city.nws_lon) if city.nws_lon is not None else None,
        city_tz=city.timezone,
        onshore_wind_dir=getattr(city, "onshore_wind_dir", None),
    )

    price_info = signals.get("market_price")
    readings = observed_readings(signals, datetime.now(timezone.utc))
    if readings is None or not price_info:
        return None, None
    metar_max = readings["metar_max"]
    wu_high = readings["wu_high"]
    running_max = readings["running_max"]
    max_source = readings["max_source"]
    wu_suspect = readings["wu_suspect"]
    wu_confirmed_for_lock = readings["wu_confirmed"]
    current_temp = readings["current_temp"]

    book = None
    if outcome.token_id:
        try:
            book = await _poly_col.get_book_summary(outcome.token_id)
        except Exception as e:
            logger.debug(f"Intraday book fetch failed for outcome {outcome.id}: {e}")
    if book is None:
        return None, None
    if book["bid"] == 0 and book["ask"] == 0:
        return None, None
    if book["spread"] > max_spread:
        return None, None

    forecast_high = blended_forecast_high(signals)
    spread_f = forecast_spread(signals)
    bucket_unit = resolve_bucket_unit(outcome)

    # ── Fix 4: cluster early-warning bias boost ──────────────────────────────
    # Register a warming surprise when this city is already running above its
    # NWP forecast. Sister cities in the same cluster will receive a bias boost
    # on subsequent evaluations within the same scan cycle.
    cluster = _city_cluster(city.name)
    if cluster and forecast_high is not None and running_max is not None:
        excess = running_max - forecast_high
        if excess > CLUSTER_WARN_THRESHOLD_F:
            existing = _cluster_warmth_today.get(cluster)
            today = date.today()
            if existing is None or existing[0] < today or existing[1] < excess:
                _cluster_warmth_today[cluster] = (today, excess, city.name)
                logger.info(
                    "Cluster warm-surprise: %s running %.1f°F > forecast %.1f°F "
                    "(+%.1f°F) — flagging '%s' cluster",
                    city.name, running_max, forecast_high, excess, cluster,
                )

    # Apply a bias boost from sister-city warming surprise (not self-triggered).
    cluster_boost, cluster_boost_note = cluster_boost_for(city.name)
    if cluster_boost > 0:
        apply_cluster_boost(signals, cluster_boost, cluster_boost_note)
        forecast_high = blended_forecast_high(signals)  # recompute with boosted bias

    prob, breakdown = estimate_intraday(
        running_max_f=running_max,
        current_temp_f=current_temp,
        minutes_since_max=minutes_since_max,
        forecast_high_f=forecast_high,
        local_hour=loc_hour,
        bucket_min=outcome.bucket_min,
        bucket_max=outcome.bucket_max,
        bucket_unit=bucket_unit,
        params=params,
        metar_max_f=metar_max,
        forecast_spread_f=spread_f,
        wu_confirmed=wu_confirmed_for_lock,
    )
    if cluster_boost > 0:
        breakdown["cluster_boost_f"] = round(cluster_boost, 2)
        breakdown["cluster_boost_note"] = cluster_boost_note
    breakdown["max_source"] = max_source
    breakdown["wu_high_f"] = float(wu_high) if wu_high is not None else None
    breakdown["wu_suspect"] = wu_suspect
    if wu_suspect:
        if max_source == "wunderground_spike_guard":
            logger.warning(
                f"Intraday: METAR max {metar_max}°F is >{WU_MAX_DISCREPANCY_F}°F above "
                f"WU {wu_high}°F for {city.name} — METAR spike, using WU as official source"
            )
        else:
            logger.warning(
                f"Intraday: WU high {wu_high}°F is >{WU_MAX_DISCREPANCY_F}°F above "
                f"METAR max {metar_max}°F for {city.name} — ignoring as suspect scrape"
            )

    yes_entry = book["ask"]
    no_entry = round(1.0 - book["bid"], 4)
    if prob >= 0.5:
        side, certainty, entry_cost = "YES", prob, yes_entry
    else:
        side, certainty, entry_cost = "NO", 1.0 - prob, no_entry

    edge = certainty - entry_cost
    if certainty < alert_thresh or edge < min_edge or edge > max_edge:
        return None, None

    if await _has_intraday_today(db, outcome.id, side, tz):
        # Already recorded today — only a lightweight re-alert on >= 1pp move.
        should, note = _realert_due(outcome.id, side, certainty)
        if should and note is not None:
            return None, {
                "city_name": city.name,
                "bucket_label": outcome.bucket_label,
                "side": side,
                "certainty": round(certainty, 4),
                "edge": round(edge, 4),
                "entry_cost": round(entry_cost, 4),
                "change_note": note,
                "breakdown": breakdown,
                "event_date": market.event_date,
            }
        return None, None

    # Fix 3: entry-price cap. At 92¢ entry we risk $4.60 to win $0.40 — even a
    # 99% win rate gives only 3¢ EV per trade, while a single yes_impossible
    # lock-failure wipes out 11 wins. Alerts still fire; only buys are gated.
    max_entry_cost = float(getattr(settings, "intraday_max_entry_cost", 0.88))
    entry_too_expensive = entry_cost > max_entry_cost

    # Entry-price floor. Across 5,418 settled intraday bets, buying at an ask
    # below 70c lost in BOTH halves of a time split — Jun-Jul -6.35pp
    # (t=-3.48), Aug-Sep -5.27pp (t=-2.77) — and dropping them was at the 99th
    # percentile against random subsets of the same size. A cheap ask on a
    # "92% sure" bet is the market disagreeing by 20-30 points, and it was the
    # market that was right (these won ~50-58%). Alerts still fire; only the
    # virtual buy is gated. 0 disables.
    min_entry_cost = float(getattr(settings, "intraday_min_entry_cost", 0.70))
    entry_too_cheap = min_entry_cost > 0 and entry_cost < min_entry_cost

    # Peak guard. On 500 settled intraday trades, those entered when fewer
    # than half of the city's days in that month had already peaked by that
    # hour won 65% vs 78% otherwise (z=3.0, both halves of a time split,
    # within cities). Recorded on every opportunity; it blocks the virtual
    # buy only when intraday_peak_guard_enabled is on (default off, so the
    # rule is measured before it acts). Alerts are never gated.
    from app.peaks.guard import share_passed
    peak_share, peak_days = await share_passed(db, city.id, market.event_date.month, loc_hour)
    peak_min = float(getattr(settings, "intraday_peak_guard_min_passed", 0.5))
    peak_guard_on = bool(getattr(settings, "intraday_peak_guard_enabled", False))
    peak_would_block = peak_share is not None and peak_share < peak_min

    # Coherence guard: never open a virtual buy on a bucket where we already
    # hold an OPEN position on the opposite side — that's a locked-in loss
    # (London 15/6 cross-bet). The contradictory signal can still alert/realert;
    # only the second virtual buy is suppressed.
    has_open_opposite = await _has_open_opposite_intraday(db, outcome.id, side)
    if has_open_opposite:
        logger.warning(
            "Intraday cross-bet blocked: %s %s %s — open %s position already "
            "exists on this bucket; suppressing contradictory virtual buy.",
            city.name, outcome.bucket_label, side,
            "YES" if side == "NO" else "NO",
        )

    create_buy = (
        certainty >= buy_thresh
        and not bool(getattr(city, "blacklisted", False))
        and not entry_too_expensive
        and not entry_too_cheap
        and not has_open_opposite
        and not (peak_guard_on and peak_would_block)
    )

    # Per-source forecast highs (bias-corrected — the same values the blend
    # actually used) for the alert display table. WU intentionally excluded —
    # it's the observation feed here, not a model.
    _SRC_LABELS = {
        "hrrr_forecast": "HRRR", "nws_forecast": "NWS",
        "gfs_forecast": "GFS", "ecmwf_forecast": "ECMWF",
        "icon_forecast": "ICON",
        "tomorrowio_forecast": "Tomorrow.io", "meteosource_forecast": "Meteosource",
    }
    forecast_sources: dict[str, float] = {
        _SRC_LABELS[key]: round(v, 1)
        for key, v in corrected_forecast_values(signals).items()
        if key in _SRC_LABELS
    }

    current_station_bias = signals.get("station_bias") or {}
    intraday_signals = {
        "_intraday": breakdown,
        "_book": book,
        "_entry_cost": float(entry_cost),
        "market_price": price_info,
        "_alert_threshold": alert_thresh,
        "_buy_threshold": buy_thresh,
        "_create_virtual_buy": bool(create_buy),
        "_entry_too_expensive": bool(entry_too_expensive),
        "_has_open_opposite": bool(has_open_opposite),
        "_max_entry_cost": max_entry_cost,
        "_entry_too_cheap": bool(entry_too_cheap),
        "_min_entry_cost": min_entry_cost,
        "_peak_passed_share": None if peak_share is None else round(peak_share, 3),
        "_peak_days": peak_days,
        "_peak_guard_would_block": bool(peak_would_block),
        "_peak_guard_enabled": peak_guard_on,
        "_peak_guard_min_passed": peak_min,
        "_wu_confirmed_for_lock": bool(wu_confirmed_for_lock),
        "_bucket_unit": bucket_unit,
        "_forecast_sources": forecast_sources,
        "_forecast_bias_f": round(float(current_station_bias.get("bias_f") or 1.5), 2),
        "_forecast_bias_is_default": bool(current_station_bias.get("is_default", True)),
    }

    opp = IntradayOpportunity(
        outcome_id=outcome.id,
        detected_at=datetime.now(timezone.utc),
        side=side,
        market_price=price_info.get("yes_price", 0.5),
        estimated_true_prob=prob,
        edge=edge,
        confidence_score=int(round(certainty * 100)),
        signals=intraday_signals,
        alert_sent=False,
        local_hour=round(loc_hour, 2),
        hours_to_peak_end=breakdown["hours_to_peak_end"],
        running_max_f=running_max,
        expected_final_max_f=breakdown["expected_final_max_f"],
        sigma_used=breakdown["sigma_used"],
        lock_state=breakdown["lock_state"],
    )
    if create_buy:
        opp.virtual_shares = shares
        opp.virtual_entry_price = float(entry_cost)
        opp.virtual_cost = float(shares) * float(entry_cost)
        opp.virtual_status = "open"
    db.add(opp)
    await db.commit()
    await db.refresh(opp)
    # Register the re-alert baseline only after the record actually exists —
    # registering before the commit would suppress today's re-alerts if the
    # insert failed.
    _realert_due(outcome.id, side, certainty)
    return opp, None
