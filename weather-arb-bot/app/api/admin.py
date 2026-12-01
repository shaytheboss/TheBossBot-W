import hashlib
import hmac
import logging
import re
import secrets
import time
from datetime import date as date_cls, datetime, timedelta, timezone
from typing import List, Optional

import httpx
from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy import delete, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.city import City
from app.models.market import Market, MarketOutcome, MarketPrice
from app.models.metar import MetarObservation
from app.models.opportunity import Opportunity
from app.models.alert import Alert, TelegramUser
from app.utils.log_buffer import recent_logs
from app.utils.polymarket_discovery import (
    GAMMA_API, build_all_candidates, fetch_event_by_slug, fetch_events_by_tag,
)
from app.utils.units import resolve_bucket_unit, temp_in_bucket

logger = logging.getLogger(__name__)

router = APIRouter()

# Admin sessions are SIGNED, not stored.
#
# They used to live in this set. The cookie lasts a week, the set lasts until
# the process restarts — so every deploy silently invalidated every session
# while the browser kept sending a cookie the server no longer recognised.
# Each request then came back 401 "Unauthorized" with no hint that the fix was
# simply to log in again. That is what broke "Shrink DB" right after a deploy.
#
# A token now carries its own expiry and an HMAC over it, so any process can
# verify it without shared memory. The set remains only as a revocation list
# for explicit logout; losing it on restart is harmless, because a revoked
# token expires on its own anyway.
_ACTIVE_TOKENS: set[str] = set()      # legacy accept-list, still honoured
_REVOKED_TOKENS: set[str] = set()
ADMIN_COOKIE_NAME = "admin_session"
ADMIN_SESSION_SECONDS = 60 * 60 * 24 * 7


def _signing_key() -> bytes:
    """Derive the HMAC key from both secrets.

    `secret_key` alone is not enough — it defaults to "changeme" and may never
    have been set. Mixing in `admin_password`, which must be configured for the
    admin UI to work at all, guarantees a real secret. Changing either one
    invalidates outstanding sessions, which is the behaviour you want.
    """
    material = f"{settings.secret_key}|{settings.admin_password}".encode()
    return hashlib.sha256(material).digest()


def _issue_token(now: Optional[int] = None) -> str:
    exp = int(now if now is not None else time.time()) + ADMIN_SESSION_SECONDS
    sig = hmac.new(_signing_key(), str(exp).encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def _token_is_valid(token: str, now: Optional[float] = None) -> bool:
    """Constant-time signature check plus expiry. Never raises."""
    try:
        exp_str, sig = token.split(".", 1)
        exp = int(exp_str)
    except (ValueError, AttributeError):
        return False
    expected = hmac.new(_signing_key(), exp_str.encode(), hashlib.sha256).hexdigest()
    if not secrets.compare_digest(sig, expected):
        return False
    return exp > (now if now is not None else time.time())


async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as db:
        yield db


def _check_admin(session: Optional[str]) -> None:
    if not settings.admin_password:
        raise HTTPException(status_code=503, detail="Admin not configured (ADMIN_PASSWORD missing)")
    if not session or session in _REVOKED_TOKENS:
        raise HTTPException(status_code=401, detail="Session expired — please log in again")
    if session in _ACTIVE_TOKENS:
        return
    if not _token_is_valid(session):
        raise HTTPException(status_code=401, detail="Session expired — please log in again")


def require_admin(admin_session: Optional[str] = Cookie(default=None, alias=ADMIN_COOKIE_NAME)):
    _check_admin(admin_session)
    return admin_session


class LoginIn(BaseModel):
    password: str


class SettingsIn(BaseModel):
    min_confidence_for_alert: Optional[int] = None
    min_edge_for_alert: Optional[float] = None
    max_days_ahead_for_alert: Optional[int] = None
    min_confidence_alert_near: Optional[float] = None
    min_confidence_alert_far: Optional[float] = None
    min_confidence_buy_near: Optional[float] = None
    min_confidence_buy_far: Optional[float] = None
    min_confidence_beta_alert: Optional[float] = None
    min_confidence_beta_buy: Optional[float] = None
    suspension_enabled: Optional[bool] = None
    suspension_consecutive_losses: Optional[int] = None
    suspension_window_trades: Optional[int] = None
    suspension_min_win_rate: Optional[float] = None
    suspension_days: Optional[int] = None
    shadow_enabled: Optional[bool] = None
    shadow_alert_mode: Optional[str] = None
    intraday_min_entry_cost: Optional[float] = None
    intraday_peak_guard_enabled: Optional[bool] = None
    nws_obs_enabled: Optional[bool] = None
    nearby_obs_enabled: Optional[bool] = None
    nearby_paper_enabled: Optional[bool] = None
    nearby_alerts_enabled: Optional[bool] = None
    realtrack_enabled: Optional[bool] = None
    realtrack_alerts_enabled: Optional[bool] = None
    realtrack_min_confidence: Optional[float] = None
    realtrack_max_days_ahead: Optional[int] = None
    realtrack_start_local_hour: Optional[int] = None
    intraday_peak_guard_min_passed: Optional[float] = None
    model_fetch_mode: Optional[str] = None
    open_meteo_extra_models: Optional[str] = None
    open_meteo_hrrr_half_hourly: Optional[bool] = None
    open_meteo_probe_enabled: Optional[bool] = None


class CityCreateIn(BaseModel):
    name: str
    primary_icao: str
    reference_icao: Optional[str] = None
    polymarket_slug: Optional[str] = None
    nws_lat: Optional[float] = None
    nws_lon: Optional[float] = None
    wunderground_url: Optional[str] = None
    timezone: str = "America/Los_Angeles"
    buoy_id: Optional[str] = None
    onshore_wind_dir: Optional[int] = None
    active: bool = True


@router.post("/login")
async def admin_login(body: LoginIn, response: Response):
    if not settings.admin_password:
        raise HTTPException(status_code=503, detail="ADMIN_PASSWORD not configured")
    if not secrets.compare_digest(body.password, settings.admin_password):
        raise HTTPException(status_code=401, detail="Wrong password")
    token = _issue_token()
    _REVOKED_TOKENS.discard(token)
    response.set_cookie(
        key=ADMIN_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=ADMIN_SESSION_SECONDS,
    )
    return {"ok": True}


@router.post("/logout")
async def admin_logout(
    response: Response,
    admin_session: Optional[str] = Cookie(default=None, alias=ADMIN_COOKIE_NAME),
):
    if admin_session:
        _ACTIVE_TOKENS.discard(admin_session)
        # A signed token cannot be un-signed, so logout records it as revoked.
        # The list is lost on restart; the token expires on its own regardless.
        _REVOKED_TOKENS.add(admin_session)
    response.delete_cookie(ADMIN_COOKIE_NAME)
    return {"ok": True}


@router.get("/me")
async def admin_me(_: str = Depends(require_admin)):
    return {"ok": True}


@router.post("/seed")
async def admin_seed(_: str = Depends(require_admin)):
    try:
        from app.utils.seed import seed_cities
        summary = await seed_cities()
        logger.info(f"Admin triggered seed: {summary}")
        return {"ok": True, **summary}
    except Exception as e:
        logger.error(f"Admin seed failed: {e}", exc_info=True)
        raise HTTPException(500, f"Seed failed: {e}")


@router.post("/discover")
async def admin_discover(_: str = Depends(require_admin)):
    from app.workers.jobs import job_discover_markets
    stats = await job_discover_markets(notify=False)
    return {"ok": True, **stats}


@router.get("/memory")
async def admin_memory(
    deep: bool = Query(default=False, description="Full heap census — FREEZES the app ~1s. Opt-in."),
    _: str = Depends(require_admin),
):
    """Memory diagnostic.

    Default (deep=false) is the LIGHT snapshot: RSS, allocator block count, GC
    counters and DB pool. Sub-millisecond, no GC pass, no heap walk — safe to
    call any time, it cannot disturb trading.

    deep=true additionally walks the whole heap to census object types. That
    holds the GIL for roughly 0.7-1.3s on a large heap, freezing the Telegram
    webhook, Polymarket fetches and the analyzer for that moment. Use it
    deliberately, when a short pause is acceptable.
    """
    from app.utils.memdiag import snapshot
    return snapshot(deep=deep)


@router.get("/db-size")
async def admin_db_size(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=100),
    exact: bool = Query(default=False, description="Exact COUNT(*) on the biggest tables (slower, definitive)"),
    indexes: bool = Query(default=True, description="Also break the space down per index"),
):
    """Database size breakdown: total, largest tables, bloat, and row counts.

    Read-only. Catalog views are cheap; `exact=true` additionally runs COUNT(*)
    on the largest tables, which is slow on a bloated table but settles what is
    really stored (the pg_stat row estimates can read 0 right after a vacuum).

    `indexes=true` adds the per-index breakdown, which the table-level view
    cannot give: market_prices measured 2,754 MB of which 1,348 MB is indexes,
    and deciding what to do about that needs to know which index holds it.
    """
    from app.utils.dbdiag import database_size, index_sizes
    out = await database_size(db, limit=limit, exact_counts=exact)
    if indexes:
        out["indexes"] = await index_sizes(db)
    return out


@router.post("/prune-old-data")
async def admin_prune_old_data(
    full: bool = Query(default=False, description="Run VACUUM FULL to reclaim disk (locks tables briefly)"),
    _: str = Depends(require_admin),
):
    """Run the retention/de-dup job on demand (also runs daily on a schedule).

    Pass ?full=true ONCE after the first big de-dup to actually shrink the disk
    (Railway Volume). VACUUM FULL takes a brief exclusive lock on the table; the
    fetch/analyzer jobs simply wait and retry, so it is safe to run live.
    """
    from app.workers.retention_job import job_prune_old_data
    summary = await job_prune_old_data(vacuum_full=full)
    return {"ok": True, **summary}


# Resolution uses the shared temp_in_bucket() helper (app/utils/units.py) so the
# admin force-resolve path and the scheduled job_check_resolutions path apply
# identical, float-dust-safe bucket math.


@router.post("/resolve-pending")
async def admin_resolve_pending(_: str = Depends(require_admin)):
    """Force-run resolution for past markets and settle stuck virtual positions.

    Two phases:
      1. Run job_check_resolutions() — handles unresolved markets the normal
         way (marks resolved + settles opportunities with alert_sent=True).
      2. Sweep stragglers: any virtual position still 'open' on a past market.
         These are typically opps where alert_sent=False (e.g. because the
         telegram bot token was missing when the opp was created, or
         send_opportunity_alert errored). The scheduled job skips them
         forever; this admin sweep settles them by checking the actual high.
    """
    from app.workers.jobs import job_check_resolutions

    today = date_cls.today()
    now = datetime.now(timezone.utc)

    # Phase 1: normal resolution job — every unsettled market, old ones included
    try:
        await job_check_resolutions(include_stragglers=True)
    except Exception as e:
        logger.error(f"Admin resolve-pending (job phase) failed: {e}", exc_info=True)
        raise HTTPException(500, f"Resolve failed: {e}")

    # Phase 2: sweep stuck open virtual positions on past markets.
    #
    # IMPORTANT: settle WIN/LOSS from Polymarket's official result ONLY — never
    # from METAR / temperature math. METAR can disagree with how Polymarket
    # actually settled the market (different station, rounding, observation
    # window), which previously produced wrong WIN/LOSS records. If Polymarket
    # has not settled a market yet, its stuck positions are left open and retried
    # on the next run.
    from app.workers.jobs import (
        _fetch_polymarket_winning_outcomes,
        _mark_outcome_winners,
    )

    settled = 0
    markets_resolved = 0
    skipped_no_poly = 0
    skipped_no_shares = 0
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(
            select(Opportunity, MarketOutcome, Market, City)
            .join(MarketOutcome, MarketOutcome.id == Opportunity.outcome_id)
            .join(Market, Market.id == MarketOutcome.market_id)
            .join(City, City.id == Market.city_id)
            .where(
                Opportunity.virtual_status == "open",
                Market.event_date < today,
            )
        )).all()

        # Group stuck-open opps by market so we query the Polymarket API once
        # per market, then settle every position on it.
        by_market: dict[int, dict] = {}
        for opp, oc, market, city in rows:
            entry = by_market.setdefault(
                market.id, {"market": market, "opps": []}
            )
            entry["opps"].append(opp)

        dirty = False
        for market_id, entry in by_market.items():
            market = entry["market"]
            outcomes = (await db.execute(
                select(MarketOutcome).where(MarketOutcome.market_id == market.id)
            )).scalars().all()

            poly_winning, poly_resolved, poly_note = (
                await _fetch_polymarket_winning_outcomes(market.external_id, outcomes)
            )
            if not poly_resolved:
                skipped_no_poly += len(entry["opps"])
                continue

            # Persist the winning bucket(s) for model-accuracy scoring.
            _mark_outcome_winners(outcomes, set(poly_winning))
            dirty = True

            for opp in entry["opps"]:
                if not opp.virtual_shares:
                    skipped_no_shares += 1
                    continue
                won = opp.outcome_id in poly_winning
                if opp.side == "YES":
                    opp.outcome = "WIN" if won else "LOSS"
                else:
                    opp.outcome = "WIN" if not won else "LOSS"
                opp.closed_at = now
                cost = float(opp.virtual_cost or 0.0)
                if opp.outcome == "WIN":
                    opp.virtual_payout = float(opp.virtual_shares) * 1.00
                    opp.virtual_status = "win"
                else:
                    opp.virtual_payout = 0.0
                    opp.virtual_status = "loss"
                opp.virtual_pnl = float(opp.virtual_payout) - cost
                settled += 1
                dirty = True

            # Mark the market resolved from Polymarket if phase 1 didn't already.
            if not market.resolved:
                win_labels = [o.bucket_label for o in outcomes if o.id in poly_winning]
                market.resolved = True
                market.resolution_value = (
                    f"{', '.join(win_labels)} (Polymarket)" if win_labels
                    else f"Polymarket: {poly_note}"
                )
                markets_resolved += 1
                dirty = True

        if dirty:
            await db.commit()

    # Final counts for the UI
    async with AsyncSessionLocal() as db:
        markets_still_pending = (await db.execute(
            select(func.count(Market.id)).where(
                Market.resolved == False, Market.event_date < today
            )
        )).scalar() or 0
        positions_still_open = (await db.execute(
            select(func.count(Opportunity.id))
            .join(MarketOutcome, MarketOutcome.id == Opportunity.outcome_id)
            .join(Market, Market.id == MarketOutcome.market_id)
            .where(
                Opportunity.virtual_status == "open",
                Market.event_date < today,
            )
        )).scalar() or 0

    logger.info(
        f"Admin resolve-pending: resolved {markets_resolved} markets, settled "
        f"{settled} stuck positions, skipped {skipped_no_poly} (not on Polymarket "
        f"yet), {skipped_no_shares} (no shares); still pending: "
        f"{markets_still_pending} markets, {positions_still_open} positions"
    )

    return {
        "ok": True,
        "markets_resolved": markets_resolved,
        "positions_settled": settled,
        "positions_skipped_not_on_poly": skipped_no_poly,
        "markets_still_pending": int(markets_still_pending),
        "positions_still_open_past_date": int(positions_still_open),
    }


@router.post("/retroactive-resolution-fix")
async def admin_retroactive_resolution_fix(_: str = Depends(require_admin)):
    """Start the retroactive resolution fix as a background task.

    Returns immediately with status="started". Poll
    GET /retroactive-resolution-fix/status for live progress.
    """
    import asyncio
    from app.workers.jobs import LAST_RETRO_FIX, job_retroactive_resolution_fix

    if LAST_RETRO_FIX.get("status") == "running":
        return {"ok": False, "already_running": True, **LAST_RETRO_FIX}

    asyncio.create_task(job_retroactive_resolution_fix())
    return {"ok": True, "started": True}


@router.get("/retroactive-resolution-fix/status")
async def admin_retro_fix_status(_: str = Depends(require_admin)):
    """Poll the current state of the retroactive resolution fix."""
    from app.workers.jobs import LAST_RETRO_FIX
    return LAST_RETRO_FIX


@router.get("/diag/polymarket")
async def admin_diag_polymarket(
    slug: str = Query(..., description="Exact Polymarket event slug to fetch"),
    _: str = Depends(require_admin),
):
    async with httpx.AsyncClient(headers={"User-Agent": "weather-arb-bot/1.0"}) as client:
        try:
            r = await client.get(
                f"{GAMMA_API}/events",
                params={"slug": slug, "limit": 1},
                timeout=20.0,
            )
        except Exception as e:
            raise HTTPException(502, f"Upstream error: {e}")
        try:
            body = r.json()
        except Exception:
            body = {"raw": r.text[:1000]}
        return {
            "status": r.status_code,
            "url": str(r.url),
            "body": body,
        }


@router.get("/diag/resolution")
async def admin_diag_resolution(
    slug: str = Query(..., description="Polymarket event slug (= market external_id)"),
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Show exactly how a market would resolve from Polymarket's own data.

    For every sub-market (bucket) it prints the raw `outcomes`, `outcomePrices`,
    `resolved`/`closed` flags, and which side we conclude won — plus how that
    maps to our stored MarketOutcome records. Use this to verify the bot's
    reading matches the Polymarket UI, byte-for-byte, before trusting WIN/LOSS.
    """
    import json as _json

    async with httpx.AsyncClient(headers={"User-Agent": "weather-arb-bot/1.0"}) as client:
        try:
            r = await client.get(
                f"{GAMMA_API}/events",
                params={"slug": slug, "limit": 1},
                timeout=20.0,
            )
        except Exception as e:
            raise HTTPException(502, f"Upstream error: {e}")
        if r.status_code != 200:
            raise HTTPException(502, f"Gamma returned HTTP {r.status_code}")
        data = r.json()

    event = (
        data[0] if isinstance(data, list) and data
        else (data if isinstance(data, dict) and data.get("slug") else None)
    )
    if not event:
        return {"slug": slug, "found": False, "buckets": []}

    def _decode(raw):
        if isinstance(raw, str):
            try:
                v = _json.loads(raw)
                return v if isinstance(v, list) else []
            except (ValueError, TypeError):
                return []
        return list(raw) if isinstance(raw, (list, tuple)) else []

    # Our stored outcomes for this market (for the mapping column).
    market = (await db.execute(
        select(Market).where(Market.external_id == slug)
    )).scalar_one_or_none()
    db_outcomes = []
    if market:
        db_outcomes = (await db.execute(
            select(MarketOutcome).where(MarketOutcome.market_id == market.id)
        )).scalars().all()
    token_to_label = {o.token_id: o.bucket_label for o in db_outcomes if o.token_id}
    label_set = {o.bucket_label.strip().lower() for o in db_outcomes}

    buckets = []
    for m in event.get("markets") or []:
        outcomes_arr = _decode(m.get("outcomes"))
        prices_arr = _decode(m.get("outcomePrices"))
        tokens_arr = _decode(m.get("clobTokenIds"))
        yes_idx = next(
            (i for i, l in enumerate(outcomes_arr) if str(l).strip().lower() == "yes"),
            0,
        )
        yes_price = None
        if yes_idx < len(prices_arr):
            try:
                yes_price = float(prices_arr[yes_idx])
            except (ValueError, TypeError):
                yes_price = None
        yes_token = str(tokens_arr[yes_idx]) if yes_idx < len(tokens_arr) else None
        label = (m.get("groupItemTitle") or m.get("question") or "?").strip()
        buckets.append({
            "bucket": label,
            "resolved": m.get("resolved"),
            "closed": m.get("closed"),
            "outcomes": outcomes_arr,
            "outcomePrices": prices_arr,
            "yes_index": yes_idx,
            "yes_price": yes_price,
            "yes_won": (yes_price is not None and yes_price >= 0.99),
            "yes_token": yes_token,
            "matches_db_token": (yes_token in token_to_label) if yes_token else False,
            "matches_db_label": label.lower() in label_set,
        })

    # Run the real resolver so the diagnostic matches production exactly.
    from app.workers.jobs import _fetch_polymarket_winning_outcomes
    winning_ids, poly_resolved, note = (
        await _fetch_polymarket_winning_outcomes(slug, db_outcomes)
        if db_outcomes else (frozenset(), False, "no DB outcomes")
    )
    winners = [
        {"outcome_id": o.id, "bucket": o.bucket_label, "side_that_wins": "YES"}
        for o in db_outcomes if o.id in winning_ids
    ]

    return {
        "slug": slug,
        "found": True,
        "title": event.get("title"),
        "poly_resolved": poly_resolved,
        "resolver_note": note,
        "winning_outcome_ids": list(winning_ids),
        "winners": winners,
        "buckets": buckets,
        "db_outcome_count": len(db_outcomes),
    }


@router.get("/diag/last-discovery")
async def admin_diag_last_discovery(_: str = Depends(require_admin)):
    from app.workers.jobs import LAST_DISCOVERY
    return LAST_DISCOVERY


@router.get("/diag/candidates")
async def admin_diag_candidates(
    _: str = Depends(require_admin), db: AsyncSession = Depends(get_db),
    days: int = Query(default=7, ge=1, le=14),
):
    cities = (await db.execute(
        select(City).where(City.active == True, City.polymarket_slug != None)
    )).scalars().all()
    candidates = build_all_candidates([c.polymarket_slug for c in cities], days)
    return {
        "city_count": len(cities),
        "days": days + 1,
        "total": len(candidates),
        "sample": [s for _c, s, _d in candidates[:30]],
    }


def _parse_iso_date(s: Optional[str], name: str) -> Optional[datetime]:
    if not s:
        return None
    try:
        d = date_cls.fromisoformat(s)
    except ValueError:
        raise HTTPException(400, f"Invalid {name}: {s!r}. Use YYYY-MM-DD.")
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


# ── Per-model forecast helpers ──────────────────────────────────────────────
# Each opportunity persists a snapshot of every weather model's forecast in its
# `signals` JSONB (written by SignalAggregator). We surface those point
# forecasts so the dashboard can show what each model predicted and, once the
# market settles on Polymarket, whether that prediction was correct.

# (signals key, display label) — order controls display order.
_MODEL_SIGNAL_LABELS: list[tuple[str, str]] = [
    ("gfs_forecast", "GFS"),
    ("ecmwf_forecast", "ECMWF"),
    ("hrrr_forecast", "HRRR"),
    ("nws_forecast", "NWS"),
    ("tomorrowio_forecast", "Tomorrow.io"),
    ("meteosource_forecast", "Meteosource"),
    ("icon_forecast", "ICON"),
    ("wunderground_forecast", "Wunderground"),
]


def _extract_model_forecasts(signals) -> dict:
    """Return {model label → predicted daily high °F} from an opp's signals."""
    out: dict = {}
    if not isinstance(signals, dict):
        return out
    for key, label in _MODEL_SIGNAL_LABELS:
        fc = signals.get(key)
        if isinstance(fc, dict):
            v = fc.get("predicted_high_f")
            if v is not None:
                try:
                    out[label] = round(float(v), 1)
                except (TypeError, ValueError):
                    pass
    ens = signals.get("gfs_ensemble")
    if isinstance(ens, dict):
        v = ens.get("p50_high_f")
        if v is None:
            v = ens.get("mean_high_f")
        if v is not None:
            try:
                out["GFS-ens"] = round(float(v), 1)
            except (TypeError, ValueError):
                pass
    return out


def _forecast_f_in_bucket(model_high_f: float, winners: list) -> Optional[bool]:
    """True if the model's °F high lands in any winning bucket.

    `winners` is a list of (bucket_unit, bucket_min, bucket_max). Returns None
    when there is no winning bucket recorded yet (market unresolved).
    """
    if not winners:
        return None
    for unit, bmin, bmax in winners:
        val = (model_high_f - 32.0) * 5.0 / 9.0 if unit == "C" else model_high_f
        if temp_in_bucket(bmin, bmax, val):
            return True
    return False


def _score_model_forecasts(model_fc: dict, winners: list) -> dict:
    """Annotate each model forecast with correctness vs the winning bucket(s).

    Returns {label → {"f": high_f, "correct": bool|None}}.
    """
    out: dict = {}
    for label, high_f in model_fc.items():
        out[label] = {"f": high_f, "correct": _forecast_f_in_bucket(high_f, winners)}
    return out


async def _winning_bounds_map(db, market_ids: set) -> dict:
    """market_id → list of (bucket_unit, bucket_min, bucket_max) for won buckets."""
    if not market_ids:
        return {}
    rows = (await db.execute(
        select(MarketOutcome).where(
            MarketOutcome.market_id.in_(market_ids),
            MarketOutcome.won == True,
        )
    )).scalars().all()
    out: dict = {}
    for oc in rows:
        out.setdefault(oc.market_id, []).append(
            (resolve_bucket_unit(oc), oc.bucket_min, oc.bucket_max)
        )
    return out


# Per-range confidence bands (not cumulative) for the Stats breakdown. Each
# position falls into exactly one band, so summing every band reproduces the
# panel totals. Cumulative thresholds were dropped because they produced
# duplicate rows whenever positions cluster in a narrow range (the bot only
# buys high-confidence opps, so 50%–90% all showed identical numbers).
_CONF_BANDS: list[tuple[int, int]] = [
    (0, 49), (50, 59), (60, 69), (70, 74), (75, 79),
    (80, 84), (85, 89), (90, 94), (95, 100),
]


def _band_stats(subset: list) -> dict:
    """Aggregate P&L stats for a slice of position rows.

    Each row must expose .virtual_status, .virtual_cost, .virtual_pnl.
    "Settled" = win/loss only; invested/net_pnl/roi are computed over those.
    `positions` counts every row in the slice (open + settled).
    """
    settled = [r for r in subset if r.virtual_status in ("win", "loss")]
    w = sum(1 for r in settled if r.virtual_status == "win")
    l = sum(1 for r in settled if r.virtual_status == "loss")
    cost = sum(float(r.virtual_cost or 0) for r in settled)
    pnl = sum(float(r.virtual_pnl or 0) for r in settled)
    n_settled = w + l
    return {
        "positions": len(subset),
        "wins": w,
        "losses": l,
        "win_rate_pct": round(w / n_settled * 100, 1) if n_settled else None,
        "invested": round(cost, 2),
        "net_pnl": round(pnl, 2),
        "roi_pct": round(pnl / cost * 100, 1) if cost > 0 else None,
    }


def _confidence_band_breakdown(rows: list) -> list:
    """Group already-filtered position rows into per-confidence-band stats.

    `rows` must each expose .confidence_score plus the fields _band_stats needs.
    Callers pass the SAME filtered row set the headline cards are computed from
    (date/city/min-conf), which guarantees the band rows reconcile with the
    panel: summing positions / invested / net_pnl across bands reproduces the
    headline totals exactly. Empty bands are omitted so the table has no blank
    rows.
    """
    out: list = []
    for lo, hi in _CONF_BANDS:
        subset = [r for r in rows if lo <= (r.confidence_score or 0) <= hi]
        if not subset:
            continue
        label = f"{lo}–{hi}%" if hi < 100 else f"{lo}–100%"
        out.append({"band": label, "min_conf": lo, "max_conf": hi, **_band_stats(subset)})
    return out


@router.get("/stats")
async def admin_stats(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    from_date: Optional[str] = Query(default=None, description="ISO YYYY-MM-DD"),
    to_date: Optional[str] = Query(default=None, description="ISO YYYY-MM-DD; inclusive"),
    city_id: Optional[int] = Query(default=None),
    date_field: str = Query(default="detected", description="'detected' or 'event'"),
    min_confidence: Optional[int] = Query(default=None, description="Minimum confidence score 0-100"),
):
    from_dt = _parse_iso_date(from_date, "from_date")
    to_dt_inc = _parse_iso_date(to_date, "to_date")
    to_dt = (to_dt_inc + timedelta(days=1)) if to_dt_inc else None
    by_event = date_field == "event"
    from_ev = from_dt.date() if (from_dt and by_event) else None
    to_ev = to_dt_inc.date() if (to_dt_inc and by_event) else None

    def opp_q(base, min_conf: Optional[int] = None):
        """Apply date/city filters (and optional confidence floor) to a query."""
        q = base
        # event_date or city filtering needs the Market join (1:1, no inflation).
        if by_event or city_id is not None:
            q = q.join(MarketOutcome, MarketOutcome.id == Opportunity.outcome_id) \
                 .join(Market, Market.id == MarketOutcome.market_id)
        if by_event:
            if from_ev is not None:
                q = q.where(Market.event_date >= from_ev)
            if to_ev is not None:
                q = q.where(Market.event_date <= to_ev)
        else:
            if from_dt is not None:
                q = q.where(Opportunity.detected_at >= from_dt)
            if to_dt is not None:
                q = q.where(Opportunity.detected_at < to_dt)
        if city_id is not None:
            q = q.where(Market.city_id == city_id)
        if min_conf is not None:
            q = q.where(Opportunity.confidence_score >= min_conf)
        return q

    # Helper so callers that always pass min_confidence don't need to repeat it.
    def fq(base):
        return opp_q(base, min_conf=min_confidence)

    total_opps = (await db.execute(fq(select(func.count(Opportunity.id))))).scalar() or 0
    alerted = (await db.execute(
        fq(select(func.count(Opportunity.id))).where(Opportunity.alert_sent == True)
    )).scalar() or 0
    wins = (await db.execute(
        fq(select(func.count(Opportunity.id))).where(Opportunity.outcome == "WIN")
    )).scalar() or 0
    losses = (await db.execute(
        fq(select(func.count(Opportunity.id))).where(Opportunity.outcome == "LOSS")
    )).scalar() or 0
    open_pos = (await db.execute(
        fq(select(func.count(Opportunity.id)))
        .where(Opportunity.alert_sent == True, Opportunity.outcome == None)
    )).scalar() or 0

    cities = (await db.execute(select(func.count(City.id)))).scalar() or 0
    markets = (await db.execute(select(func.count(Market.id)))).scalar() or 0
    outcomes = (await db.execute(select(func.count(MarketOutcome.id)))).scalar() or 0
    outcomes_with_token = (
        await db.execute(
            select(func.count(MarketOutcome.id)).where(MarketOutcome.token_id != None)
        )
    ).scalar() or 0
    telegram_users = (await db.execute(select(func.count(TelegramUser.id)))).scalar() or 0

    win_rate = round(wins / max(wins + losses, 1) * 100, 1)

    positions_opened = (await db.execute(
        fq(select(func.count(Opportunity.id)))
        .where(Opportunity.virtual_shares != None)
    )).scalar() or 0
    # Cost of CLOSED positions only (win + loss) — used together with total_payout
    # and net_pnl so the three numbers are internally consistent:
    #   net_pnl = total_payout - total_cost  (within closed positions)
    total_cost = (await db.execute(
        fq(select(func.coalesce(func.sum(Opportunity.virtual_cost), 0.0)))
        .where(Opportunity.virtual_status.in_(["win", "loss"]))
    )).scalar() or 0.0
    # Cost of still-open positions = money at risk, not yet resolved
    open_cost = (await db.execute(
        fq(select(func.coalesce(func.sum(Opportunity.virtual_cost), 0.0)))
        .where(Opportunity.virtual_status == "open")
    )).scalar() or 0.0
    total_payout = (await db.execute(
        fq(select(func.coalesce(func.sum(Opportunity.virtual_payout), 0.0)))
        .where(Opportunity.virtual_status.in_(["win", "loss"]))
    )).scalar() or 0.0
    net_pnl = (await db.execute(
        fq(select(func.coalesce(func.sum(Opportunity.virtual_pnl), 0.0)))
        .where(Opportunity.virtual_status.in_(["win", "loss"]))
    )).scalar() or 0.0
    pos_wins = (await db.execute(
        fq(select(func.count(Opportunity.id)))
        .where(Opportunity.virtual_status == "win")
    )).scalar() or 0
    pos_losses = (await db.execute(
        fq(select(func.count(Opportunity.id)))
        .where(Opportunity.virtual_status == "loss")
    )).scalar() or 0
    pos_win_rate = round(pos_wins / max(pos_wins + pos_losses, 1) * 100, 1)
    # avg_cost across all opened positions (closed + open)
    avg_cost = (float(total_cost + open_cost) / positions_opened) if positions_opened else 0.0
    best_pnl = (await db.execute(
        fq(select(func.max(Opportunity.virtual_pnl)))
        .where(Opportunity.virtual_status.in_(["win", "loss"]))
    )).scalar()
    worst_pnl = (await db.execute(
        fq(select(func.min(Opportunity.virtual_pnl)))
        .where(Opportunity.virtual_status.in_(["win", "loss"]))
    )).scalar()

    # ── Performance by confidence band ──────────────────────────────────────
    band_rows = (await db.execute(
        fq(
            select(
                Opportunity.confidence_score,
                Opportunity.virtual_status,
                Opportunity.virtual_cost,
                Opportunity.virtual_pnl,
            )
        ).where(Opportunity.virtual_shares != None)
    )).all()
    by_confidence_band = _confidence_band_breakdown(band_rows)

    # ── Alpha vs Beta comparison (single GROUP BY query) ─────────────────────
    est_col = func.coalesce(Opportunity.estimator, "alpha").label("est")
    est_rows = (await db.execute(
        fq(select(
            est_col,
            func.count(Opportunity.id).label("total"),
            func.count(Opportunity.id).filter(Opportunity.alert_sent == True).label("alerted"),
            func.count(Opportunity.id).filter(Opportunity.outcome == "WIN").label("wins"),
            func.count(Opportunity.id).filter(Opportunity.outcome == "LOSS").label("losses"),
            func.count(Opportunity.id).filter(Opportunity.virtual_shares != None).label("positions"),
            func.count(Opportunity.id).filter(Opportunity.virtual_status == "win").label("pos_wins"),
            func.count(Opportunity.id).filter(Opportunity.virtual_status == "loss").label("pos_losses"),
            func.coalesce(
                func.sum(Opportunity.virtual_cost).filter(
                    Opportunity.virtual_status.in_(["win", "loss"])
                ), 0.0
            ).label("cost"),
            func.coalesce(
                func.sum(Opportunity.virtual_pnl).filter(
                    Opportunity.virtual_status.in_(["win", "loss"])
                ), 0.0
            ).label("pnl"),
        )).group_by(est_col)
    )).all()
    by_estimator = [
        {
            "estimator": r.est,
            "total": r.total,
            "alerted": r.alerted,
            "wins": r.wins,
            "losses": r.losses,
            "win_rate_pct": round(r.wins / max(r.wins + r.losses, 1) * 100, 1),
            "positions": r.positions,
            "pos_wins": r.pos_wins,
            "pos_losses": r.pos_losses,
            "pos_win_rate_pct": round(r.pos_wins / max(r.pos_wins + r.pos_losses, 1) * 100, 1),
            "cost": round(float(r.cost), 2),
            "pnl": round(float(r.pnl), 2),
        }
        for r in est_rows
    ]

    return {
        "filter": {
            "from_date": from_date,
            "to_date": to_date,
            "city_id": city_id,
            "min_confidence": min_confidence,
        },
        "opportunities": {
            "total": total_opps,
            "alerted": alerted,
            "open": open_pos,
            "wins": wins,
            "losses": losses,
            "win_rate_pct": win_rate,
        },
        "positions": {
            "opened": positions_opened,
            "total_cost": round(float(total_cost), 2),        # closed positions only
            "open_cost": round(float(open_cost), 2),          # still-open (at risk)
            "total_payout": round(float(total_payout), 2),
            "net_pnl": round(float(net_pnl), 2),
            "wins": pos_wins,
            "losses": pos_losses,
            "win_rate_pct": pos_win_rate,
            "avg_cost": round(avg_cost, 2),
            "best_pnl": round(float(best_pnl), 2) if best_pnl is not None else None,
            "worst_pnl": round(float(worst_pnl), 2) if worst_pnl is not None else None,
        },
        "inventory": {
            "cities": cities,
            "markets": markets,
            "outcomes": outcomes,
            "outcomes_with_token": outcomes_with_token,
            "telegram_users": telegram_users,
        },
        "by_confidence_band": by_confidence_band,
        "by_estimator": by_estimator,
    }


@router.get("/model-skill")
async def admin_model_skill(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    city_id: Optional[int] = Query(default=None),
):
    """מאגר דיוק-המודלים המנוהל — הטבלה החיה שמזינה את משקולות החיזוי.

    כל שורה = (עיר, מודל) על חלון המדידה המתגלגל: דגימות, פגיעות בדלי
    שפולימרקט סגרה, מרחק ממוצע, הטיה חתומה, והמשקל הסופי [0.5-1.5]
    שהבוט היומי והתוך-יומי משתמשים בו בפועל.
    """
    from app.models.model_skill import ModelSkill
    from app.analyzers.model_skill import MIN_SAMPLES
    q = (
        select(ModelSkill, City.name)
        .join(City, City.id == ModelSkill.city_id)
        .order_by(City.name, ModelSkill.source, ModelSkill.days_ahead)
    )
    if city_id is not None:
        q = q.where(ModelSkill.city_id == city_id)
    rows = (await db.execute(q)).all()
    return {
        "min_samples": MIN_SAMPLES,
        "rows": [
            {
                "city_id": r.ModelSkill.city_id,
                "city": r.name,
                "source": r.ModelSkill.source,
                # days_ahead = כמה ימים לפני יום האירוע פורסמה התחזית הנמדדת
                "days_ahead": r.ModelSkill.days_ahead,
                "samples": r.ModelSkill.samples,
                "hits": r.ModelSkill.hits,
                "hit_rate": r.ModelSkill.hit_rate,
                "mae_f": r.ModelSkill.mae_f,
                "bias_f": r.ModelSkill.bias_f,
                "weight": r.ModelSkill.weight,
                # משקל פעיל = יש מספיק דגימות; אחרת המודל עדיין ניטרלי
                "active": r.ModelSkill.samples >= MIN_SAMPLES,
                "window_days": r.ModelSkill.window_days,
                "last_event_date": (
                    r.ModelSkill.last_event_date.isoformat()
                    if r.ModelSkill.last_event_date else None
                ),
                "updated_at": (
                    r.ModelSkill.updated_at.isoformat()
                    if r.ModelSkill.updated_at else None
                ),
            }
            for r in rows
        ],
    }


@router.get("/model-skill/csv")
async def admin_model_skill_csv(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    city_id: Optional[int] = Query(default=None),
):
    """CSV export of the model-skill table — one row per (city, source, days_ahead).

    Download with: curl -b admin_session=... /admin/model-skill/csv > model_skill.csv
    """
    from app.utils.csv_stream import stream_csv, stream_rows
    from app.models.model_skill import ModelSkill
    from app.analyzers.model_skill import MIN_SAMPLES

    q = (
        select(ModelSkill, City.name)
        .join(City, City.id == ModelSkill.city_id)
        .order_by(City.name, ModelSkill.source, ModelSkill.days_ahead)
    )
    if city_id is not None:
        q = q.where(ModelSkill.city_id == city_id)

    fields = [
        "city_id", "city", "source", "days_ahead", "samples", "hits",
        "hit_rate", "mae_f", "bias_f", "weight", "active",
        "window_days", "last_event_date", "updated_at",
    ]

    async def rows_for(session):
        async for r in stream_rows(session, q):
            ms = r.ModelSkill
            yield {
                "city_id": ms.city_id,
                "city": r.name,
                "source": ms.source,
                "days_ahead": ms.days_ahead,
                "samples": ms.samples,
                "hits": ms.hits,
                "hit_rate": round(ms.hit_rate, 4) if ms.hit_rate is not None else "",
                "mae_f": round(ms.mae_f, 4) if ms.mae_f is not None else "",
                "bias_f": round(ms.bias_f, 4) if ms.bias_f is not None else "",
                "weight": round(ms.weight, 4) if ms.weight is not None else "",
                "active": ms.samples >= MIN_SAMPLES,
                "window_days": ms.window_days,
                "last_event_date": ms.last_event_date.isoformat() if ms.last_event_date else "",
                "updated_at": ms.updated_at.isoformat() if ms.updated_at else "",
            }

    return await stream_csv("model_skill.csv", fields, rows_for)


# Deterministic models we flatten into per-model columns for the backtest export.
_BACKTEST_SOURCES = ["GFS (global)", "ECMWF", "HRRR (3km CONUS)", "NWS (official)",
                     "Tomorrow.io", "Meteosource", "ICON (DWD)"]


@router.get("/export/backtest-csv")
async def admin_export_backtest_csv(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    days: int = Query(default=90, ge=1, le=400),
    estimator: Optional[str] = Query(default=None, description="alpha, beta, or omit for both"),
):
    """Export settled opportunities WITH their per-model forecast breakdown.

    This is the backtest training set: for every resolved (win/loss) opportunity
    in the last `days`, one row containing the decision-time inputs (each model's
    bias-corrected forecast and its P(in bucket), the ensemble stats, sigma, the
    per-city model weights) plus the entry price, stated confidence, and the
    ACTUAL outcome. Everything needed to reconstruct how the % was computed and
    to backtest alternative scoring — nothing is inferred, it is exactly what the
    estimator saw at decision time (stored in Opportunity.signals).

    Download: curl -b admin_session=... "/admin/export/backtest-csv?days=90" > backtest.csv
    """
    from app.utils.csv_stream import stream_csv, stream_rows

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    q = (
        select(Opportunity, MarketOutcome, Market, City.name)
        .join(MarketOutcome, MarketOutcome.id == Opportunity.outcome_id)
        .join(Market, Market.id == MarketOutcome.market_id)
        .join(City, City.id == Market.city_id)
        .where(
            Opportunity.virtual_status.in_(["win", "loss"]),
            Opportunity.detected_at >= cutoff,
        )
        .order_by(Opportunity.detected_at)
    )
    if estimator in ("alpha", "beta"):
        q = q.where(Opportunity.estimator == estimator)

    base_cols = [
        "detected_at", "estimator", "city", "bucket_label", "side", "days_ahead",
        "confidence", "calibrated_confidence", "entry_price", "market_yes_price",
        "edge", "sigma_used", "ensemble_n", "ensemble_hits", "ensemble_smoothed_pct",
        "det_avg", "n_global_det", "forecast_std_dev_f", "virtual_status", "pnl",
    ]
    model_cols = []
    for s in _BACKTEST_SOURCES:
        key = s.split(" ")[0].lower().replace(".", "")
        model_cols += [f"{key}_fc", f"{key}_p", f"{key}_wt"]

    async def rows_for(session):
        # Streamed in batches: an Opportunity carries its full `signals` audit
        # trail (~4.4 KB/row), so materialising 90 days of them at once was the
        # single largest allocation this process made.
        async for opp, outcome, market, city_name in stream_rows(session, q):
            yield _backtest_row(opp, outcome, market, city_name)

    def _backtest_row(opp, outcome, market, city_name) -> dict:
        sig = opp.signals or {}
        blend = sig.get("_blend") or sig.get("_beta_breakdown") or {}
        ens = blend.get("ensemble") or {}
        det = {d.get("source"): d for d in (blend.get("deterministic") or [])}
        days_ahead = blend.get("days_ahead")
        row = {
            "detected_at": opp.detected_at.isoformat() if opp.detected_at else "",
            "estimator": opp.estimator or "alpha",
            "city": city_name,
            "bucket_label": outcome.bucket_label,
            "side": opp.side,
            "days_ahead": days_ahead if days_ahead is not None else "",
            "confidence": opp.confidence_score,
            "calibrated_confidence": sig.get("_calibrated_confidence", ""),
            "entry_price": sig.get("_entry_cost", ""),
            "market_yes_price": (sig.get("market_price") or {}).get("yes_price", ""),
            "edge": float(opp.edge) if opp.edge is not None else "",
            "sigma_used": blend.get("sigma_used", ""),
            "ensemble_n": ens.get("n", ""),
            "ensemble_hits": ens.get("hits", ""),
            "ensemble_smoothed_pct": ens.get("smoothed_pct", ""),
            "det_avg": blend.get("det_avg", ""),
            "n_global_det": blend.get("n_global_det", ""),
            "forecast_std_dev_f": blend.get("forecast_std_dev_f", ""),
            "virtual_status": opp.virtual_status,
            "pnl": opp.virtual_pnl if opp.virtual_pnl is not None else "",
        }
        for s in _BACKTEST_SOURCES:
            key = s.split(" ")[0].lower().replace(".", "")
            d = det.get(s) or {}
            row[f"{key}_fc"] = d.get("value_f", "")
            row[f"{key}_p"] = d.get("p_in_bucket", "")
            row[f"{key}_wt"] = d.get("weight", "")
        return row

    return await stream_csv("backtest.csv", base_cols + model_cols, rows_for)


@router.get("/collector-miss/csv")
async def admin_collector_miss_csv(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    city_id: Optional[int] = Query(default=None),
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
):
    """CSV export of collector_miss — which weather sources failed per city/date.

    Use this to identify systematic data gaps: e.g. ECMWF never responding for
    Tokyo, or Tomorrow.io unconfigured. Grouped by (city, source, reason) with
    a miss_count so repeated failures on different dates are collapsed.
    """
    from app.utils.csv_stream import stream_csv, stream_rows
    from app.models.collector_miss import CollectorMiss

    from_dt = _parse_iso_date(from_date, "from_date")
    to_dt_inc = _parse_iso_date(to_date, "to_date")

    q = (
        select(
            City.id.label("city_id"),
            City.name.label("city"),
            CollectorMiss.source,
            CollectorMiss.miss_reason,
            func.count(CollectorMiss.id).label("miss_count"),
            func.min(CollectorMiss.event_date).label("first_seen"),
            func.max(CollectorMiss.event_date).label("last_seen"),
        )
        .join(City, City.id == CollectorMiss.city_id)
        .group_by(City.id, City.name, CollectorMiss.source, CollectorMiss.miss_reason)
        .order_by(City.name, CollectorMiss.source)
    )
    if city_id is not None:
        q = q.where(CollectorMiss.city_id == city_id)
    if from_dt is not None:
        q = q.where(CollectorMiss.event_date >= from_dt.date())
    if to_dt_inc is not None:
        q = q.where(CollectorMiss.event_date <= to_dt_inc.date())

    fields = ["city_id", "city", "source", "miss_reason",
              "miss_count", "first_seen", "last_seen"]

    async def rows_for(session):
        async for r in stream_rows(session, q):
            yield {
                "city_id": r.city_id,
                "city": r.city,
                "source": r.source,
                "miss_reason": r.miss_reason,
                "miss_count": r.miss_count,
                "first_seen": r.first_seen.isoformat() if r.first_seen else "",
                "last_seen": r.last_seen.isoformat() if r.last_seen else "",
            }

    return await stream_csv("collector_miss.csv", fields, rows_for)


@router.post("/model-skill/refresh")
async def admin_model_skill_refresh(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """עדכון ידני מיידי של מאגר דיוק-המודלים (אותו חישוב כמו ה-job)."""
    from app.analyzers.model_skill import update_model_skill
    summary = await update_model_skill(db)
    return summary


@router.get("/model-accuracy")
async def admin_model_accuracy(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
    city_id: Optional[int] = Query(default=None),
    date_field: str = Query(default="detected", description="'detected' or 'event'"),
):
    """Per-model forecast accuracy over settled markets.

    For every resolved opportunity we compare each weather model's captured
    point forecast against the bucket Polymarket actually settled (MarketOutcome.won).
    A model is "correct" for that opportunity when its predicted daily high lands
    in the winning bucket. Results are aggregated overall and per city so we can
    see which models perform best where (and potentially weight them per city).
    """
    from_dt = _parse_iso_date(from_date, "from_date")
    to_dt_inc = _parse_iso_date(to_date, "to_date")
    to_dt = (to_dt_inc + timedelta(days=1)) if to_dt_inc else None
    by_event = date_field == "event"

    q = (
        select(Opportunity, Market.id, City.name)
        .join(MarketOutcome, MarketOutcome.id == Opportunity.outcome_id)
        .join(Market, Market.id == MarketOutcome.market_id)
        .join(City, City.id == Market.city_id)
        .where(Market.resolved == True, Opportunity.outcome.in_(["WIN", "LOSS"]))
        # Ordered so the per-(market, model, day) dedup below keeps the LATEST
        # forecast captured that day.
        .order_by(Opportunity.detected_at)
    )
    if by_event:
        if from_dt is not None:
            q = q.where(Market.event_date >= from_dt.date())
        if to_dt_inc is not None:
            q = q.where(Market.event_date <= to_dt_inc.date())
    else:
        if from_dt is not None:
            q = q.where(Opportunity.detected_at >= from_dt)
        if to_dt is not None:
            q = q.where(Opportunity.detected_at < to_dt)
    if city_id is not None:
        q = q.where(Market.city_id == city_id)

    rows = (await db.execute(q)).all()
    winners_map = await _winning_bounds_map(db, {mid for _o, mid, _c in rows})

    # Dedupe per (market, model, detection-day): a market re-detected many
    # times would otherwise be counted once per opportunity row and dominate
    # the accuracy ranking. Rows are ordered by detected_at, so later
    # detections of the same day overwrite earlier ones (latest forecast wins).
    dedup: dict = {}
    for opp, mid, city_name in rows:
        winners = winners_map.get(mid, [])
        if not winners:
            continue  # market resolved but winner bucket not recorded yet
        day = opp.detected_at.date() if opp.detected_at else None
        model_fc = _extract_model_forecasts(opp.signals)
        for label, high_f in model_fc.items():
            dedup[(mid, label, day)] = (label, high_f, winners, city_name)

    # tally[label] = [correct, total]; city_tally[city][label] = [correct, total]
    tally: dict = {}
    city_tally: dict = {}
    for label, high_f, winners, city_name in dedup.values():
        correct = _forecast_f_in_bucket(high_f, winners)
        if correct is None:
            continue
        t = tally.setdefault(label, [0, 0])
        t[1] += 1
        if correct:
            t[0] += 1
        ct = city_tally.setdefault(city_name or "—", {}).setdefault(label, [0, 0])
        ct[1] += 1
        if correct:
            ct[0] += 1

    def _rank(d: dict) -> list:
        items = [
            {
                "model": label,
                "correct": c,
                "total": n,
                "pct": round(100 * c / n, 1) if n else None,
            }
            for label, (c, n) in d.items()
        ]
        items.sort(key=lambda x: (x["pct"] if x["pct"] is not None else -1), reverse=True)
        return items

    by_city = []
    for cname, models in sorted(city_tally.items()):
        ranked = _rank(models)
        best = ranked[0] if ranked else None
        by_city.append({"city": cname, "best_model": best, "models": ranked})

    return {
        "filter": {
            "from_date": from_date, "to_date": to_date,
            "city_id": city_id, "date_field": date_field,
        },
        "overall": _rank(tally),
        "by_city": by_city,
    }


@router.get("/positions")
async def admin_positions(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
    city_id: Optional[int] = Query(default=None),
    date_field: str = Query(default="detected", description="'detected' or 'event'"),
    limit: int = Query(default=500, le=5000),
):
    from_dt = _parse_iso_date(from_date, "from_date")
    to_dt_inc = _parse_iso_date(to_date, "to_date")
    to_dt = (to_dt_inc + timedelta(days=1)) if to_dt_inc else None
    by_event = date_field == "event"

    q = (
        select(Opportunity, MarketOutcome, Market, City)
        .join(MarketOutcome, MarketOutcome.id == Opportunity.outcome_id)
        .join(Market, Market.id == MarketOutcome.market_id)
        .join(City, City.id == Market.city_id)
        .where(Opportunity.virtual_shares != None)
        .order_by(desc(Opportunity.detected_at))
        .limit(limit)
    )
    if by_event:
        if from_dt is not None:
            q = q.where(Market.event_date >= from_dt.date())
        if to_dt_inc is not None:
            q = q.where(Market.event_date <= to_dt_inc.date())
    else:
        if from_dt is not None:
            q = q.where(Opportunity.detected_at >= from_dt)
        if to_dt is not None:
            q = q.where(Opportunity.detected_at < to_dt)
    if city_id is not None:
        q = q.where(Market.city_id == city_id)

    rows = (await db.execute(q)).all()
    winners_map = await _winning_bounds_map(db, {m.id for _o, _oc, m, _c in rows})
    out = []
    for opp, oc, market, city in rows:
        model_fc = _extract_model_forecasts(opp.signals)
        out.append({
            "id": opp.id,
            "detected_at": opp.detected_at.isoformat() if opp.detected_at else None,
            "event_date": market.event_date.isoformat() if market.event_date else None,
            "city": city.name,
            "market": market.question,
            "bucket": oc.bucket_label,
            "side": opp.side,
            "shares": opp.virtual_shares,
            "entry_price": float(opp.virtual_entry_price) if opp.virtual_entry_price is not None else None,
            "cost": float(opp.virtual_cost) if opp.virtual_cost is not None else None,
            "payout": float(opp.virtual_payout) if opp.virtual_payout is not None else None,
            "pnl": float(opp.virtual_pnl) if opp.virtual_pnl is not None else None,
            "status": opp.virtual_status,
            "outcome": opp.outcome,
            # Mirror the data shown on the Opportunities screen so a position
            # row carries its own probability estimate / edge / link, and the
            # alert text stays reachable via /opportunities/{id}/alert using
            # this same opp id (the existing "View" modal endpoint).
            "true_prob": float(opp.estimated_true_prob) if opp.estimated_true_prob is not None else None,
            "market_price": float(opp.market_price) if opp.market_price is not None else None,
            "edge": float(opp.edge) if opp.edge is not None else None,
            "confidence": opp.confidence_score,
            # Per-model forecasts captured at detection time, scored against the
            # winning bucket once the market settled (correct=None if unresolved).
            "model_forecasts": _score_model_forecasts(
                model_fc, winners_map.get(market.id, [])
            ),
            "market_url": (
                f"https://polymarket.com/event/{market.external_id}"
                if market.external_id else None
            ),
            "estimator": opp.estimator or "alpha",
        })
    return out


def _stat_block(items: list[dict]) -> dict:
    """Summarise a group of settled bets: win-rate, Brier, calibration gap, P&L.

    Each item is {pred, won, pnl, entry}. `pred` is the model probability for
    the side actually taken (0-1), `won` is 1/0, `pnl` is virtual P&L (may be
    None), `entry` is the per-share entry price paid (0-1, the break-even
    win-rate for that bet).
    """
    n = len(items)
    if n == 0:
        return {
            "n": 0, "wins": 0, "win_rate": None, "avg_pred": None,
            "brier": None, "calibration_gap": None, "net_pnl": 0.0,
            "avg_entry": None, "breakeven_win_rate": None, "edge_real": None,
        }
    wins = sum(it["won"] for it in items)
    win_rate = wins / n
    avg_pred = sum(it["pred"] for it in items) / n
    brier = sum((it["pred"] - it["won"]) ** 2 for it in items) / n
    pnls = [it["pnl"] for it in items if it["pnl"] is not None]
    net_pnl = sum(pnls) if pnls else 0.0
    entries = [it["entry"] for it in items if it["entry"] is not None]
    avg_entry = (sum(entries) / len(entries)) if entries else None
    return {
        "n": n,
        "wins": wins,
        "win_rate": round(win_rate * 100, 1),
        "avg_pred": round(avg_pred * 100, 1),
        # How far the model's stated confidence is above its real hit-rate.
        # Positive = overconfident.
        "calibration_gap": round((avg_pred - win_rate) * 100, 1),
        "brier": round(brier, 4),
        "net_pnl": round(net_pnl, 2),
        "avg_entry": round(avg_entry * 100, 1) if avg_entry is not None else None,
        # Break-even win-rate for these bets == average entry price.
        "breakeven_win_rate": round(avg_entry * 100, 1) if avg_entry is not None else None,
        # Real edge = actual win-rate minus what you had to pay (break-even).
        # Negative = losing money on average even if win-rate looks high.
        "edge_real": (
            round((win_rate - avg_entry) * 100, 1) if avg_entry is not None else None
        ),
    }


@router.get("/lessons")
async def admin_lessons(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
    city_id: Optional[int] = Query(default=None),
):
    """Calibration / post-mortem report over settled opportunities.

    Turns the accumulated WIN/LOSS history into actionable lessons: how
    overconfident the model is, whether bets actually make money after the
    break-even price, and where the errors concentrate (lead time, city,
    side, entry-price band, open-ended buckets).
    """
    from_dt = _parse_iso_date(from_date, "from_date")
    to_dt_inc = _parse_iso_date(to_date, "to_date")
    to_dt = (to_dt_inc + timedelta(days=1)) if to_dt_inc else None

    q = (
        select(Opportunity, MarketOutcome, Market, City)
        .join(MarketOutcome, MarketOutcome.id == Opportunity.outcome_id)
        .join(Market, Market.id == MarketOutcome.market_id)
        .join(City, City.id == Market.city_id)
        .where(Opportunity.outcome.in_(["WIN", "LOSS"]))
        .order_by(desc(Opportunity.detected_at))
    )
    if from_dt is not None:
        q = q.where(Opportunity.detected_at >= from_dt)
    if to_dt is not None:
        q = q.where(Opportunity.detected_at < to_dt)
    if city_id is not None:
        q = q.where(Market.city_id == city_id)

    rows = (await db.execute(q)).all()

    items: list[dict] = []
    by_lead: dict = {}
    by_city: dict = {}
    by_side: dict = {}
    by_price_band: dict = {}
    by_conf_band: dict = {}
    open_ended: list[dict] = []
    closed_bucket: list[dict] = []

    def _band_label(p: float) -> str:
        # 10pp confidence bands from 50% upward.
        lo = int(p * 10) * 10
        return f"{lo}-{lo + 10}%"

    def _price_band_label(e: Optional[float]) -> str:
        if e is None:
            return "unknown"
        if e < 0.50:
            return "<50¢"
        if e < 0.65:
            return "50-64¢"
        if e < 0.75:
            return "65-74¢"
        if e < 0.85:
            return "75-84¢"
        return "85¢+"

    for opp, oc, market, city in rows:
        true_prob = float(opp.estimated_true_prob)
        pred = (1.0 - true_prob) if opp.side == "NO" else true_prob
        won = 1 if opp.outcome == "WIN" else 0
        pnl = float(opp.virtual_pnl) if opp.virtual_pnl is not None else None
        entry = float(opp.virtual_entry_price) if opp.virtual_entry_price is not None else None

        lead = None
        if market.event_date and opp.detected_at:
            lead = (market.event_date - opp.detected_at.date()).days

        item = {"pred": pred, "won": won, "pnl": pnl, "entry": entry}
        items.append(item)

        lead_key = "same-day" if lead == 0 else (f"{lead}-day" if lead is not None else "unknown")
        by_lead.setdefault(lead_key, []).append(item)
        by_city.setdefault(city.name, []).append(item)
        by_side.setdefault(opp.side, []).append(item)
        by_price_band.setdefault(_price_band_label(entry), []).append(item)
        by_conf_band.setdefault(_band_label(pred), []).append(item)

        if oc.bucket_min is None or oc.bucket_max is None:
            open_ended.append(item)
        else:
            closed_bucket.append(item)

    def _map(d: dict) -> dict:
        return {k: _stat_block(v) for k, v in d.items()}

    return {
        "filter": {"from_date": from_date, "to_date": to_date, "city_id": city_id},
        "overall": _stat_block(items),
        "by_confidence_band": _map(by_conf_band),
        "by_lead_time": _map(by_lead),
        "by_city": _map(by_city),
        "by_side": _map(by_side),
        "by_entry_price": _map(by_price_band),
        "bucket_shape": {
            "open_ended": _stat_block(open_ended),   # "X or higher" / "X or lower"
            "closed_range": _stat_block(closed_bucket),
        },
    }


@router.get("/opportunities")
async def admin_opportunities(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=500, le=5000),
    only_alerted: bool = Query(default=False),
    outcome: Optional[str] = Query(default=None),
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
    city_id: Optional[int] = Query(default=None),
    date_field: str = Query(default="detected", description="'detected' or 'event'"),
    estimator: Optional[str] = Query(default=None, description="'alpha' or 'beta'"),
):
    from_dt = _parse_iso_date(from_date, "from_date")
    to_dt_inc = _parse_iso_date(to_date, "to_date")
    to_dt = (to_dt_inc + timedelta(days=1)) if to_dt_inc else None
    by_event = date_field == "event"

    # Single joined query for every row's outcome/market/city. The previous
    # version issued 3 extra queries PER opportunity (an N+1 that became a
    # timeout risk once the row cap was raised so date-range listings are
    # complete). The outcome→market→city chain is 1:1, so the joins never
    # inflate the row count.
    q = (
        select(Opportunity, MarketOutcome, Market, City)
        .join(MarketOutcome, MarketOutcome.id == Opportunity.outcome_id)
        .join(Market, Market.id == MarketOutcome.market_id)
        .join(City, City.id == Market.city_id)
        .order_by(desc(Opportunity.detected_at))
        .limit(limit)
    )
    if only_alerted:
        q = q.where(Opportunity.alert_sent == True)
    if outcome:
        q = q.where(Opportunity.outcome == outcome.upper())
    if city_id is not None:
        q = q.where(Market.city_id == city_id)
    if estimator:
        if estimator == "alpha":
            q = q.where(
                (Opportunity.estimator == "alpha") | (Opportunity.estimator.is_(None))
            )
        else:
            q = q.where(Opportunity.estimator == estimator)
    if by_event:
        if from_dt is not None:
            q = q.where(Market.event_date >= from_dt.date())
        if to_dt_inc is not None:
            q = q.where(Market.event_date <= to_dt_inc.date())
    else:
        if from_dt is not None:
            q = q.where(Opportunity.detected_at >= from_dt)
        if to_dt is not None:
            q = q.where(Opportunity.detected_at < to_dt)

    rows = (await db.execute(q)).all()
    winners_map = await _winning_bounds_map(db, {m.id for _o, _oc, m, _c in rows})
    out = []
    for opp, oc, market, city in rows:
        out.append({
            "id": opp.id,
            "detected_at": opp.detected_at.isoformat() if opp.detected_at else None,
            "city": city.name if city else None,
            "market": market.question if market else None,
            "market_url": (
                f"https://polymarket.com/event/{market.external_id}"
                if market and market.external_id else None
            ),
            "event_date": (
                market.event_date.isoformat()
                if market and market.event_date else None
            ),
            "bucket": oc.bucket_label if oc else None,
            "side": opp.side,
            "market_price": float(opp.market_price) if opp.market_price is not None else None,
            "true_prob": float(opp.estimated_true_prob) if opp.estimated_true_prob is not None else None,
            "edge": float(opp.edge) if opp.edge is not None else None,
            "confidence": opp.confidence_score,
            "alert_sent": opp.alert_sent,
            "outcome": opp.outcome,
            "closed_at": opp.closed_at.isoformat() if opp.closed_at else None,
            "estimator": opp.estimator or "alpha",
            "model_forecasts": _score_model_forecasts(
                _extract_model_forecasts(opp.signals), winners_map.get(market.id, [])
            ),
        })
    return out


@router.get("/opportunities/{opp_id}/alert")
async def admin_opportunity_alert(
    opp_id: int,
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Return the full Telegram alert text for an opportunity.

    The text is the same message that was sent to users at detection time,
    so this is effectively the audit trail for why the opportunity was
    flagged.
    """
    opp = (await db.execute(
        select(Opportunity).where(Opportunity.id == opp_id)
    )).scalar_one_or_none()
    if not opp:
        raise HTTPException(404, "Opportunity not found")

    alert = (await db.execute(
        select(Alert)
        .where(Alert.opportunity_id == opp_id)
        .order_by(desc(Alert.sent_at))
        .limit(1)
    )).scalar_one_or_none()

    return {
        "opportunity_id": opp_id,
        "message_text": alert.message_text if alert else None,
        "sent_at": alert.sent_at.isoformat() if alert and alert.sent_at else None,
        "alert_sent": opp.alert_sent,
    }


# ── ⚡ Intraday subsystem (separate table, separate stats; see INTRADAY.md) ──

@router.get("/intraday/positions")
async def admin_intraday_positions(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
    city_id: Optional[int] = Query(default=None),
    date_field: str = Query(default="detected", description="'detected' or 'event'"),
    limit: int = Query(default=5000, le=5000),
):
    from app.models.intraday import IntradayOpportunity
    from_dt = _parse_iso_date(from_date, "from_date")
    to_dt_inc = _parse_iso_date(to_date, "to_date")
    to_dt = (to_dt_inc + timedelta(days=1)) if to_dt_inc else None
    by_event = date_field == "event"

    q = (
        select(IntradayOpportunity, MarketOutcome, Market, City)
        .join(MarketOutcome, MarketOutcome.id == IntradayOpportunity.outcome_id)
        .join(Market, Market.id == MarketOutcome.market_id)
        .join(City, City.id == Market.city_id)
        .order_by(desc(IntradayOpportunity.detected_at))
        .limit(limit)
    )
    if by_event:
        if from_dt is not None:
            q = q.where(Market.event_date >= from_dt.date())
        if to_dt_inc is not None:
            q = q.where(Market.event_date <= to_dt_inc.date())
    else:
        if from_dt is not None:
            q = q.where(IntradayOpportunity.detected_at >= from_dt)
        if to_dt is not None:
            q = q.where(IntradayOpportunity.detected_at < to_dt)
    if city_id is not None:
        q = q.where(Market.city_id == city_id)

    rows = (await db.execute(q)).all()
    out = []
    for opp, oc, market, city in rows:
        out.append({
            "id": opp.id,
            "detected_at": opp.detected_at.isoformat() if opp.detected_at else None,
            "event_date": market.event_date.isoformat() if market.event_date else None,
            "city": city.name,
            "market": market.question,
            "bucket": oc.bucket_label,
            "side": opp.side,
            "confidence": opp.confidence_score,
            "true_prob": float(opp.estimated_true_prob) if opp.estimated_true_prob is not None else None,
            "edge": float(opp.edge) if opp.edge is not None else None,
            "local_hour": opp.local_hour,
            "hours_to_peak_end": opp.hours_to_peak_end,
            "running_max_f": opp.running_max_f,
            "expected_final_max_f": opp.expected_final_max_f,
            "sigma_used": opp.sigma_used,
            "lock_state": opp.lock_state,
            "shares": opp.virtual_shares,
            "entry_price": opp.virtual_entry_price,
            "cost": opp.virtual_cost,
            "payout": opp.virtual_payout,
            "pnl": opp.virtual_pnl,
            "status": opp.virtual_status,
            "outcome": opp.outcome,
            "market_url": (
                f"https://polymarket.com/event/{market.external_id}"
                if market.external_id else None
            ),
        })
    return out


@router.get("/intraday/stats")
async def admin_intraday_stats(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
    city_id: Optional[int] = Query(default=None),
):
    """Headline numbers + the four learning-loop breakdowns:
    by detection hour, by certainty band, by lock state, by city."""
    from app.models.intraday import IntradayOpportunity
    from_dt = _parse_iso_date(from_date, "from_date")
    to_dt_inc = _parse_iso_date(to_date, "to_date")
    to_dt = (to_dt_inc + timedelta(days=1)) if to_dt_inc else None

    q = (
        select(IntradayOpportunity, City.name.label("city_name"))
        .join(MarketOutcome, MarketOutcome.id == IntradayOpportunity.outcome_id)
        .join(Market, Market.id == MarketOutcome.market_id)
        .join(City, City.id == Market.city_id)
    )
    if from_dt is not None:
        q = q.where(IntradayOpportunity.detected_at >= from_dt)
    if to_dt is not None:
        q = q.where(IntradayOpportunity.detected_at < to_dt)
    if city_id is not None:
        q = q.where(Market.city_id == city_id)

    rows = (await db.execute(q)).all()

    def _bucket_stats(items):
        n = len(items)
        settled = [o for o in items if o.virtual_status in ("win", "loss")]
        wins = sum(1 for o in settled if o.virtual_status == "win")
        invested = sum(float(o.virtual_cost or 0) for o in settled)
        pnl = sum(float(o.virtual_pnl or 0) for o in settled)
        return {
            "positions": n,
            "settled": len(settled),
            "wins": wins,
            "win_rate": round(100.0 * wins / len(settled), 1) if settled else None,
            "invested": round(invested, 2),
            "pnl": round(pnl, 2),
            "roi_pct": round(100.0 * pnl / invested, 1) if invested > 0 else None,
        }

    opps = [r.IntradayOpportunity for r in rows]
    buys = [o for o in opps if o.virtual_shares]
    open_pos = [o for o in buys if o.virtual_status == "open"]

    # by detection hour (2-hour bands of local time)
    by_hour = {}
    for o in buys:
        if o.local_hour is None:
            continue
        band = f"{int(o.local_hour // 2) * 2:02d}-{int(o.local_hour // 2) * 2 + 2:02d}"
        by_hour.setdefault(band, []).append(o)

    # by certainty band (2-point)
    by_conf = {}
    for o in buys:
        band_lo = (o.confidence_score // 2) * 2
        by_conf.setdefault(f"{band_lo}-{band_lo + 1}", []).append(o)

    # by lock state
    by_lock = {}
    for o in buys:
        key = o.lock_state or "no_lock"
        by_lock.setdefault(key, []).append(o)

    # by city
    by_city = {}
    for r in rows:
        o = r.IntradayOpportunity
        if o.virtual_shares:
            by_city.setdefault(r.city_name, []).append(o)

    return {
        "totals": _bucket_stats(buys),
        "alerts_total": len(opps),
        "open_positions": len(open_pos),
        "by_hour": {k: _bucket_stats(v) for k, v in sorted(by_hour.items())},
        "by_confidence": {k: _bucket_stats(v) for k, v in sorted(by_conf.items())},
        "by_lock": {k: _bucket_stats(v) for k, v in sorted(by_lock.items())},
        "by_city": {k: _bucket_stats(v) for k, v in sorted(by_city.items())},
    }


@router.get("/intraday/basket-history")
async def admin_basket_history(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
):
    """All intraday positions that are part of a basket play, grouped by basket_id."""
    from app.models.intraday import IntradayOpportunity
    from_dt = _parse_iso_date(from_date, "from_date")
    to_dt_inc = _parse_iso_date(to_date, "to_date")
    to_dt = (to_dt_inc + timedelta(days=1)) if to_dt_inc else None

    q = (
        select(IntradayOpportunity, MarketOutcome.bucket_label, City.name.label("city_name"))
        .join(MarketOutcome, MarketOutcome.id == IntradayOpportunity.outcome_id)
        .join(Market, Market.id == MarketOutcome.market_id)
        .join(City, City.id == Market.city_id)
        .where(IntradayOpportunity.basket_id.isnot(None))
        .order_by(IntradayOpportunity.basket_id, IntradayOpportunity.detected_at)
    )
    if from_dt:
        q = q.where(IntradayOpportunity.detected_at >= from_dt)
    if to_dt:
        q = q.where(IntradayOpportunity.detected_at < to_dt)

    rows = (await db.execute(q)).all()

    baskets: dict[str, dict] = {}
    for r in rows:
        opp = r.IntradayOpportunity
        bid = opp.basket_id
        if bid not in baskets:
            baskets[bid] = {
                "basket_id": bid,
                "city": r.city_name,
                "detected_at": opp.detected_at.isoformat() if opp.detected_at else None,
                "legs": [],
                "total_cost": 0.0,
                "total_pnl": 0.0,
                "wins": 0,
                "losses": 0,
            }
        b = baskets[bid]
        b["legs"].append({
            "bucket": r.bucket_label,
            "side": opp.side,
            "entry_price": opp.virtual_entry_price,
            "cost": float(opp.virtual_cost or 0),
            "pnl": float(opp.virtual_pnl or 0),
            "status": opp.virtual_status,
        })
        b["total_cost"] = round(b["total_cost"] + float(opp.virtual_cost or 0), 2)
        b["total_pnl"] = round(b["total_pnl"] + float(opp.virtual_pnl or 0), 2)
        if opp.virtual_status == "win":
            b["wins"] += 1
        elif opp.virtual_status == "loss":
            b["losses"] += 1

    return {"baskets": list(baskets.values())}


@router.get("/cities")
async def admin_cities(_: str = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(City).order_by(City.name))).scalars().all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "primary_icao": c.primary_icao,
            "reference_icao": c.reference_icao,
            "polymarket_slug": c.polymarket_slug,
            "wunderground_url": c.wunderground_url,
            "timezone": c.timezone,
            "buoy_id": c.buoy_id,
            "nws_lat": float(c.nws_lat) if c.nws_lat else None,
            "nws_lon": float(c.nws_lon) if c.nws_lon else None,
            "onshore_wind_dir": getattr(c, "onshore_wind_dir", None),
            "active": c.active,
            "blacklisted": bool(getattr(c, "blacklisted", False)),
            "suspended_until": c.suspended_until.isoformat() if getattr(c, "suspended_until", None) else None,
            "suspension_reason": getattr(c, "suspension_reason", None),
            "intraday_enabled": bool(getattr(c, "intraday_enabled", True)),
        }
        for c in rows
    ]


@router.post("/cities", status_code=201)
async def admin_city_create(
    body: CityCreateIn,
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    payload = body.model_dump()
    payload["primary_icao"] = payload["primary_icao"].strip().upper()
    if payload.get("reference_icao"):
        payload["reference_icao"] = payload["reference_icao"].strip().upper()

    if len(payload["primary_icao"]) > 4:
        raise HTTPException(
            400,
            f"primary_icao must be a 4-character ICAO station code (e.g. KBOS, EGLL). "
            f"Got '{payload['primary_icao']}' ({len(payload['primary_icao'])} chars)."
        )
    if payload.get("reference_icao") and len(payload["reference_icao"]) > 4:
        raise HTTPException(
            400,
            f"reference_icao must be a 4-character ICAO station code. "
            f"Got '{payload['reference_icao']}' ({len(payload['reference_icao'])} chars)."
        )

    if not payload.get("wunderground_url"):
        payload["wunderground_url"] = ""

    city = City(**payload)
    db.add(city)
    await db.commit()
    await db.refresh(city)
    logger.info(f"Admin created city #{city.id} {city.name} ({city.primary_icao})")
    return {"ok": True, "id": city.id, "name": city.name}


@router.patch("/cities/{city_id}")
async def admin_city_update(
    city_id: int,
    payload: dict,
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(City).where(City.id == city_id))
    city = res.scalar_one_or_none()
    if not city:
        raise HTTPException(404, "City not found")
    str_fields = (
        "name", "primary_icao", "reference_icao", "polymarket_slug",
        "wunderground_url", "timezone", "buoy_id",
    )
    for k in str_fields:
        if k in payload:
            val = payload[k]
            if k in ("primary_icao", "reference_icao") and val:
                val = str(val).strip().upper()
            setattr(city, k, val)
    if "active" in payload:
        city.active = bool(payload["active"])
    if "blacklisted" in payload:
        city.blacklisted = bool(payload["blacklisted"])
    if "onshore_wind_dir" in payload:
        v = payload["onshore_wind_dir"]
        if v is None or v == "":
            city.onshore_wind_dir = None
        else:
            v = int(v)
            if not (0 <= v <= 359):
                raise HTTPException(400, "onshore_wind_dir must be 0-359 (compass degrees)")
            city.onshore_wind_dir = v
    if "suspended_until" in payload:
        v = payload["suspended_until"]
        if v is None or v == "":
            city.suspended_until = None
            city.suspension_reason = None
        else:
            from datetime import datetime, timezone
            try:
                city.suspended_until = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
                if city.suspended_until.tzinfo is None:
                    city.suspended_until = city.suspended_until.replace(tzinfo=timezone.utc)
            except ValueError:
                raise HTTPException(400, "suspended_until must be an ISO-8601 datetime")
    if "suspension_reason" in payload:
        city.suspension_reason = payload["suspension_reason"] or None
    if "intraday_enabled" in payload:
        city.intraday_enabled = bool(payload["intraday_enabled"])
    for k in ("nws_lat", "nws_lon"):
        if k in payload and payload[k] is not None:
            setattr(city, k, float(payload[k]))
    await db.commit()
    return {"ok": True}


@router.delete("/cities/{city_id}", status_code=204)
async def admin_city_delete(
    city_id: int,
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(City).where(City.id == city_id))
    city = res.scalar_one_or_none()
    if not city:
        raise HTTPException(404, "City not found")
    city_name = city.name
    await db.delete(city)
    await db.commit()
    logger.info(f"Admin deleted city #{city_id} {city_name}")
    return Response(status_code=204)


@router.get("/stations/audit")
async def admin_stations_audit(_: str = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    """Each city's METAR and Wunderground stations against the station its
    Polymarket markets actually resolve on. Read-only: nothing is changed
    here. Uses the stored market descriptions first and asks Gamma only when
    the stored text was truncated before the station link."""
    from app.utils.station_audit import audit_cities
    async with httpx.AsyncClient(headers={"User-Agent": "weather-arb-bot/1.0"}) as client:
        rows = await audit_cities(db, client)
    from app.utils.station_audit import ACTIONABLE, VERDICT_NOT_WU, VERDICT_OK
    return {
        "cities": [r.as_dict() for r in rows],
        # Counted separately on purpose. The first version lumped "could not
        # read the rules" in with real mismatches and reported 47 of 48.
        "ok": sum(1 for r in rows if r.verdict == VERDICT_OK),
        "mismatches": sum(1 for r in rows if r.verdict in ACTIONABLE),
        "not_wunderground": sum(1 for r in rows if r.verdict == VERDICT_NOT_WU),
        "unread": sum(1 for r in rows if r.verdict == "unknown"),
        "with_field_problems": sum(1 for r in rows if r.notes),
    }


@router.post("/stations/apply/{city_id}")
async def admin_stations_apply(
    city_id: int, _: str = Depends(require_admin), db: AsyncSession = Depends(get_db),
):
    """Point one city at its Polymarket resolution station.

    The comparison is recomputed here rather than taken from the request, so
    the screen can never push a station the server did not itself find in the
    market rules. The old primary moves to reference_icao, so it keeps being
    collected and the change is reversible from the Cities tab.
    """
    from app.utils.station_audit import ACTIONABLE, apply_fix, audit_cities
    city = await db.get(City, city_id)
    if city is None:
        raise HTTPException(404, "city not found")
    async with httpx.AsyncClient(headers={"User-Agent": "weather-arb-bot/1.0"}) as client:
        audit = (await audit_cities(db, client, [city]))[0]
    if audit.verdict not in ACTIONABLE:
        raise HTTPException(409, f"nothing to apply: {audit.verdict} — {audit.advice}")
    changes = apply_fix(city, audit)
    await db.commit()
    logger.warning(f"[stations] {city.name} re-pointed to {audit.resolution_icao}: {changes}")
    return {"ok": True, "city": city.name,
            "changes": {k: {"from": v[0], "to": v[1]} for k, v in changes.items()}}


@router.get("/shadow/status")
async def admin_shadow_status(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """What the shadow study did on its last run, and how big it has grown.

    The run figures come from memory and the size from the catalog — this view
    must not scan the table it is describing.
    """
    from sqlalchemy import text as _text
    from app.shadow.snapshot import LAST_RUN
    size_mb = None
    try:
        b = (await db.execute(_text(
            "SELECT pg_total_relation_size('shadow_snapshots')"
        ))).scalar()
        size_mb = round((b or 0) / 1024 / 1024, 1)
    except Exception:
        await db.rollback()          # not Postgres, or table not migrated yet
    return {
        "enabled": getattr(settings, "shadow_enabled", True),
        "alert_mode": getattr(settings, "shadow_alert_mode", "summary"),
        "retention_days": getattr(settings, "shadow_retention_days", 45),
        "table_size_mb": size_mb,
        "last_run": dict(LAST_RUN) or None,
    }


@router.get("/shadow/csv")
async def admin_shadow_csv(
    _: str = Depends(require_admin),
    days: int = Query(default=45, ge=1, le=400),
    zipped: bool = Query(default=False),
    since: Optional[date_cls] = Query(default=None, description="Only snapshots taken from this day (UTC) on; overrides `days`"),
):
    """Every shadow snapshot with its bucket, city and — once resolved —
    whether that bucket won. The raw material for the per-time-window
    analysis. Streams, so it never holds the export in memory.

    `since` exists because the full window no longer fits a phone upload even
    zipped (~30 MB on 5 Nov); a follow-up export only needs the new days."""
    from app.shadow.models import ShadowSnapshot
    from app.utils.csv_stream import stream_csv, stream_rows_by_day

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    if since is not None:
        # Never further back than the longest `days` allows.
        cutoff = max(datetime(since.year, since.month, since.day, tzinfo=timezone.utc),
                     now - timedelta(days=400))
    q = (
        select(ShadowSnapshot, MarketOutcome.bucket_label, MarketOutcome.won, City.name)
        .join(MarketOutcome, MarketOutcome.id == ShadowSnapshot.outcome_id)
        .join(City, City.id == ShadowSnapshot.city_id)
        # A market whose date was corrected (last year's New York / London
        # events stored under this year's date — migration 028) no longer
        # matches the date its snapshots were taken for: leave those rows out
        # of the export. They are kept in the table, not deleted.
        .join(Market, Market.id == ShadowSnapshot.market_id)
        .where(Market.event_date == ShadowSnapshot.event_date)
    )
    fields = ["taken_at", "city", "event_date", "market_id", "outcome_id", "bucket",
              "hours_to_close", "local_hour", "model_p", "raw_p", "normalized",
              "market_p", "bid", "ask", "price_live", "price_job_age_min",
              "n_sources", "forecast_age_min", "forecast_high_f", "sigma",
              "intraday_p", "v2_p", "v2_mu", "won"]

    async def rows_for(session):
        # One day at a time: the single query over ~1.5M rows failed in
        # production on 23 Oct and the export came back empty.
        async for snap, label, won, city in stream_rows_by_day(
                session, q, ShadowSnapshot.taken_at, cutoff, now + timedelta(minutes=1)):
            yield {
                "taken_at": snap.taken_at.isoformat(), "city": city,
                "event_date": snap.event_date.isoformat(), "market_id": snap.market_id,
                "outcome_id": snap.outcome_id, "bucket": label,
                "hours_to_close": round(snap.hours_to_close, 2),
                "local_hour": snap.local_hour,
                "model_p": round(snap.model_p, 4), "raw_p": round(snap.raw_p, 4),
                "normalized": snap.normalized,
                "market_p": "" if snap.market_p is None else round(snap.market_p, 4),
                "bid": "" if snap.bid is None else round(snap.bid, 4),
                "ask": "" if snap.ask is None else round(snap.ask, 4),
                "price_live": "" if snap.price_live is None else int(snap.price_live),
                "price_job_age_min": snap.price_job_age_min,
                "n_sources": snap.n_sources, "forecast_age_min": snap.forecast_age_min,
                "forecast_high_f": snap.forecast_high_f, "sigma": snap.sigma,
                "intraday_p": snap.intraday_p,
                "v2_p": snap.v2_p, "v2_mu": snap.v2_mu,
                "won": "" if won is None else int(won),
            }

    return await stream_csv("shadow.csv", fields, rows_for, zipped=zipped)


@router.get("/model-runs/csv")
async def admin_model_runs_csv(
    _: str = Depends(require_admin),
    days: int = Query(default=30, ge=1, le=60),
    zipped: bool = Query(default=False),
    since: Optional[date_cls] = Query(default=None, description="Only values detected from this day (UTC) on; overrides `days`"),
):
    """Every recorded change of an Open-Meteo model's forecast high, per city
    and date (model_run_values): which run said what, and when it appeared."""
    from app.models.model_run_value import ModelRunValue
    from app.utils.csv_stream import stream_csv, stream_rows_by_day

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    if since is not None:
        cutoff = max(datetime(since.year, since.month, since.day, tzinfo=timezone.utc),
                     now - timedelta(days=60))
    q = (select(ModelRunValue, City.name)
         .join(City, City.id == ModelRunValue.city_id))
    fields = ["detected_at", "prev_fetch_at", "source", "city", "forecast_for_date", "high_f"]

    async def rows_for(session):
        async for v, city in stream_rows_by_day(
                session, q, ModelRunValue.detected_at, cutoff, now + timedelta(minutes=1)):
            yield {"detected_at": v.detected_at.isoformat(),
                   "prev_fetch_at": "" if v.prev_fetch_at is None else v.prev_fetch_at.isoformat(),
                   "source": v.source, "city": city,
                   "forecast_for_date": v.forecast_for_date.isoformat(), "high_f": round(v.high_f, 2)}

    return await stream_csv("model_runs.csv", fields, rows_for, zipped=zipped)


@router.get("/nearby/report")
async def admin_nearby_report(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    days: int = Query(default=30, ge=1, le=120),
    from_date: Optional[date_cls] = Query(default=None, description="Event date from (overrides `days`)"),
    to_date: Optional[date_cls] = Query(default=None, description="Event date to, inclusive"),
    city_id: Optional[int] = Query(default=None),
):
    """The nearby-station paper test: every signal, what a buy would have paid
    at the live ask, how the market moved after it, and — once settled — the
    result. Small table; one query. Summary figures follow the filters."""
    from zoneinfo import ZoneInfo
    from app.nearby import job as nearby_job
    from app.nearby import paper as nearby_paper
    from app.nearby.models import NearbySignal

    q = (select(NearbySignal, City.name, City.timezone, MarketOutcome.bucket_label, MarketOutcome.won,
                Market.external_id)
         .join(City, City.id == NearbySignal.city_id)
         .join(MarketOutcome, MarketOutcome.id == NearbySignal.outcome_id)
         .join(Market, Market.id == NearbySignal.market_id))
    if from_date is not None:
        q = q.where(NearbySignal.event_date >= from_date)
    else:
        q = q.where(NearbySignal.signaled_at >= datetime.now(timezone.utc) - timedelta(days=days))
    if to_date is not None:
        q = q.where(NearbySignal.event_date <= to_date)
    if city_id is not None:
        q = q.where(NearbySignal.city_id == city_id)
    rows = (await db.execute(q.order_by(desc(NearbySignal.signaled_at)))).all()

    def local(at, tz):
        if at is None:
            return None
        at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
        return at.astimezone(ZoneInfo(tz or "UTC")).strftime("%H:%M")
    out = []
    for s, city, tz, bucket, won, slug in rows:
        mid = None if s.bid is None or s.ask is None else (s.bid + s.ask) / 2
        out.append({
            "at": s.signaled_at.isoformat(), "city": city, "city_id": s.city_id, "date": s.event_date.isoformat(),
            "local_time": local(s.signaled_at, tz), "first_seen_local": local(s.first_seen_at, tz),
            "local_hour": s.local_hour, "bucket": bucket, "nearby": f"{s.n_falling}/{s.n_nearby}",
            "spread": None if s.bid is None or s.ask is None else round(s.ask - s.bid, 4),
            "link": f"https://polymarket.com/event/{slug}" if slug else None,
            "result": "open" if won is None else ("won" if won else "lost"),
            "ask": s.ask, "bid": s.bid, "ask_size": s.ask_size, "tradable": bool(s.tradable),
            "waited_min": None if s.first_seen_at is None or not s.tradable
            else round((s.signaled_at - s.first_seen_at).total_seconds() / 60),
            # What buying 10 / 30 minutes later would have cost vs the signal's
            # ask (the paper buy holds to settlement, so only the ask matters).
            # The mid's move is kept for research only: on a wide book it is the
            # bid catching up, not money (R-2026-11-30b).
            "ask_move_10": None if s.ask_10 is None or s.ask is None else round(s.ask_10 - s.ask, 4),
            "ask_move_30": None if s.ask_30 is None or s.ask is None else round(s.ask_30 - s.ask, 4),
            "mid_move_10": None if s.mid_10 is None or mid is None else round(s.mid_10 - mid, 4),
            "mid_move_30": None if s.mid_30 is None or mid is None else round(s.mid_30 - mid, 4),
            "won": None if won is None else bool(won),
            "pnl_per_share": None if won is None or s.ask is None else round(int(won) - s.ask, 4),
        })

    def mean(xs):
        xs = [x for x in xs if x is not None]
        return round(sum(xs) / len(xs), 4) if xs else None
    # The result counts only signals that could actually have been bought at
    # that ask (signal.tradable); the rest are shown, never scored.
    buyable = [r for r in out if r["tradable"]]
    settled = [r for r in buyable if r["won"] is not None]
    return {
        "days": days,
        "signals": len(out),
        "tradable": len(buyable),
        "settled": len(settled),
        "wins": sum(1 for r in settled if r["won"]),
        "avg_ask": mean([r["ask"] for r in buyable]),
        "avg_spread": mean([None if r["ask"] is None or r["bid"] is None else r["ask"] - r["bid"] for r in out]),
        "pnl_per_share_at_ask": mean([r["pnl_per_share"] for r in settled]),
        "total_pnl_one_share_each": round(sum(r["pnl_per_share"] for r in settled if r["pnl_per_share"] is not None), 2),
        "avg_ask_move_10": mean([r["ask_move_10"] for r in buyable]),
        "avg_ask_move_30": mean([r["ask_move_30"] for r in buyable]),
        "last_run": dict(nearby_job.LAST_RUN),
        "today": nearby_paper.today_summary(),
        "by_city": _nearby_by_city(out),
        "rows": out,
    }


#: Settled buyable signals a city needs before its own figures mean anything.
NEARBY_ENOUGH = 30


def _nearby_by_city(rows: list[dict]) -> list[dict]:
    """Per city: signals, buyable, settled, won, average ask, result per share
    at the ask (buyable and settled), and what ALL settled signals would have
    made. `enough` says whether the city has enough settled buyable signals
    to be judged on its own."""
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["city"], []).append(r)
    out = []
    for city, rs in sorted(by.items()):
        buy = [r for r in rs if r["tradable"]]
        settled = [r for r in buy if r["won"] is not None]
        anyset = [r for r in rs if r["won"] is not None and r["pnl_per_share"] is not None]
        asks = [r["ask"] for r in buy if r["ask"] is not None]
        out.append({
            "city": city, "signals": len(rs), "buyable": len(buy), "settled": len(settled),
            "wins": sum(1 for r in settled if r["won"]),
            "win_rate": round(sum(1 for r in settled if r["won"]) / len(settled), 3) if settled else None,
            "avg_ask": round(sum(asks) / len(asks), 4) if asks else None,
            "pnl_per_share": round(sum(r["pnl_per_share"] for r in settled) / len(settled), 4) if settled else None,
            "would_pnl_all": round(sum(r["pnl_per_share"] for r in anyset) / len(anyset), 4) if anyset else None,
            "enough": len(settled) >= NEARBY_ENOUGH,
        })
    return out


@router.get("/nearby/stations")
async def admin_nearby_stations(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    days: int = Query(default=90, ge=1, le=365),
    city_id: Optional[int] = Query(default=None),
):
    """Each city's settlement station and its nearby stations: distance,
    direction, how much each helped on Jul-Nov history, and — from the live
    paper signals — in how many signals it was past its own high and how
    those signals settled."""
    from app.nearby.models import NearbySignal
    from app.nearby.stations import NEARBY, NEARBY_HISTORY

    q = select(City.id, City.name, City.primary_icao).where(City.active == True)
    if city_id is not None:
        q = q.where(City.id == city_id)
    cities = [(cid, name, (icao or "").upper()) for cid, name, icao in (await db.execute(q)).all()
              if (icao or "").upper() in NEARBY]
    since = datetime.now(timezone.utc) - timedelta(days=days)
    live: dict[tuple[int, str], dict] = {}
    for city_id_, detail, won in (await db.execute(
            select(NearbySignal.city_id, NearbySignal.detail, MarketOutcome.won)
            .join(MarketOutcome, MarketOutcome.id == NearbySignal.outcome_id)
            .where(NearbySignal.signaled_at >= since))).all():
        for d in detail or []:
            if (d.get("below_f") or 0) < 1.0:
                continue
            k = live.setdefault((city_id_, d.get("icao")), {"past_high": 0, "settled": 0, "won": 0})
            k["past_high"] += 1
            if won is not None:
                k["settled"] += 1
                k["won"] += int(bool(won))
    compass = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
    out = []
    for cid, name, target in sorted(cities, key=lambda c: c[1]):
        for icao, km, bearing in NEARBY[target]:
            hist = NEARBY_HISTORY.get((target, icao), (None, None))
            lv = live.get((cid, icao), {"past_high": 0, "settled": 0, "won": 0})
            out.append({"city": name, "city_id": cid, "settlement": target, "station": icao, "km": km,
                        "direction": compass[int((bearing + 22.5) // 45) % 8], "bearing": bearing,
                        "hist_lift_jul_sep": hist[0], "hist_lift_oct_nov": hist[1], **lv})
    return {"days": days, "rows": out}


@router.get("/realtrack/report")
async def admin_realtrack_report(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    days: int = Query(default=30, ge=1, le=365),
    from_date: Optional[date_cls] = Query(default=None, description="Event date from (overrides `days`)"),
    to_date: Optional[date_cls] = Query(default=None, description="Event date to, inclusive"),
    city_id: Optional[int] = Query(default=None),
):
    """The real track: every same-day, high-confidence virtual buy at the live
    price, and — once its market settles — the result. Small table; one query.
    Summary figures follow the filters."""
    from zoneinfo import ZoneInfo
    from app.realtrack import track as realtrack
    from app.realtrack.models import RealTrackBuy

    q = (select(RealTrackBuy, City.name, City.timezone, MarketOutcome.bucket_label, MarketOutcome.won,
                Market.external_id)
         .join(City, City.id == RealTrackBuy.city_id)
         .join(MarketOutcome, MarketOutcome.id == RealTrackBuy.outcome_id)
         .join(Market, Market.id == RealTrackBuy.market_id))
    if from_date is not None:
        q = q.where(RealTrackBuy.event_date >= from_date)
    else:
        q = q.where(RealTrackBuy.bought_at >= datetime.now(timezone.utc) - timedelta(days=days))
    if to_date is not None:
        q = q.where(RealTrackBuy.event_date <= to_date)
    if city_id is not None:
        q = q.where(RealTrackBuy.city_id == city_id)
    rows = (await db.execute(q.order_by(desc(RealTrackBuy.bought_at)))).all()

    out = []
    for b, city, tz, bucket, outcome_won, slug in rows:
        at = b.bought_at if b.bought_at.tzinfo else b.bought_at.replace(tzinfo=timezone.utc)
        won = realtrack.result_of(b.side, outcome_won)
        pnl = None if won is None else round(int(won) - b.price, 4)
        # Stored as the YES book; shown in the side that was bought.
        bid, ask = realtrack.side_book(b.side, b.bid, b.ask)
        out.append({
            "at": at.isoformat(), "local_time": at.astimezone(ZoneInfo(tz or "UTC")).strftime("%H:%M"),
            "city": city, "city_id": b.city_id, "date": b.event_date.isoformat(),
            "bucket": bucket, "side": b.side, "model": b.estimator, "confidence": b.confidence,
            "price": b.price, "bid": bid, "ask": ask, "spread": round(ask - bid, 4),
            "shares": b.shares, "research_open": bool(b.research_open), "alerted": bool(b.alerted),
            "link": realtrack.event_url(slug),
            "result": "open" if won is None else ("won" if won else "lost"),
            "won": won, "pnl_per_share": pnl,
            "pnl": None if pnl is None else round(pnl * b.shares, 2),
        })

    settled = [r for r in out if r["won"] is not None]

    def mean(xs):
        xs = [x for x in xs if x is not None]
        return round(sum(xs) / len(xs), 4) if xs else None
    return {
        "days": days,
        "buys": len(out),
        "settled": len(settled),
        "wins": sum(1 for r in settled if r["won"]),
        "avg_price": mean([r["price"] for r in out]),
        "avg_confidence": mean([r["confidence"] for r in out]),
        "pnl_per_share": mean([r["pnl_per_share"] for r in settled]),
        "total_pnl": round(sum(r["pnl"] for r in settled), 2),
        "research_open": sum(1 for r in out if r["research_open"]),
        "rule": {"min_confidence": getattr(settings, "realtrack_min_confidence", 0.91),
                 "max_days_ahead": getattr(settings, "realtrack_max_days_ahead", 0),
                 "start_local_hour": getattr(settings, "realtrack_start_local_hour", 0),
                 "enabled": getattr(settings, "realtrack_enabled", True)},
        "last_run": dict(realtrack.LAST_RUN),
        "by_city": _realtrack_by_city(out),
        "rows": out,
    }


def _realtrack_by_city(rows: list[dict]) -> list[dict]:
    """Per city: buys, settled, won, win rate, average price and result.
    `enough` marks ~30 settled buys, before which a city's figures are mostly luck."""
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["city"], []).append(r)
    out = []
    for city, rs in sorted(by.items()):
        settled = [r for r in rs if r["won"] is not None]
        wins = sum(1 for r in settled if r["won"])
        out.append({
            "city": city, "buys": len(rs), "settled": len(settled), "wins": wins,
            "win_rate": round(wins / len(settled), 3) if settled else None,
            "avg_price": round(sum(r["price"] for r in rs) / len(rs), 4),
            "pnl_per_share": round(sum(r["pnl_per_share"] for r in settled) / len(settled), 4) if settled else None,
            "total_pnl": round(sum(r["pnl"] for r in settled), 2),
            "enough": len(settled) >= NEARBY_ENOUGH,
        })
    return out


@router.get("/metar/csv")
async def admin_metar_csv(
    _: str = Depends(require_admin),
    days: int = Query(default=14, ge=1, le=60),
    zipped: bool = Query(default=False),
    since: Optional[date_cls] = Query(default=None, description="Only observations from this day (UTC) on; overrides `days`"),
):
    """Stored METARs of every settlement station, reference station and nearby
    station (app/nearby/), each labelled with its city and role. Read station
    by station on the (icao, observed_at) index."""
    from app.nearby.stations import NEARBY
    from app.utils.csv_stream import stream_csv

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    if since is not None:
        cutoff = max(datetime(since.year, since.month, since.day, tzinfo=timezone.utc),
                     now - timedelta(days=60))

    async def rows_for(session):
        roles: dict[str, tuple[str, str]] = {}
        for name, primary, reference in (await session.execute(
                select(City.name, City.primary_icao, City.reference_icao))).all():
            if primary:
                roles.setdefault(primary.upper(), (name, "settlement"))
                for icao, _, _ in NEARBY.get(primary.upper(), ()):
                    roles.setdefault(icao, (name, "nearby"))
            if reference:
                roles.setdefault(reference.upper(), (name, "reference"))
        for icao in sorted(roles):
            city, role = roles[icao]
            rows = (await session.execute(
                select(MetarObservation.observed_at, MetarObservation.temperature_f,
                       MetarObservation.wind_direction, MetarObservation.wind_speed_kt)
                .where(MetarObservation.icao == icao, MetarObservation.observed_at >= cutoff)
                .order_by(MetarObservation.observed_at))).all()
            for at, temp, wdir, wspd in rows:
                yield {"observed_at": at.isoformat(), "icao": icao, "city": city, "role": role,
                       "temperature_f": "" if temp is None else float(temp),
                       "wind_direction": "" if wdir is None else wdir,
                       "wind_speed_kt": "" if wspd is None else wspd}

    return await stream_csv("metar.csv", ["observed_at", "icao", "city", "role", "temperature_f",
                                          "wind_direction", "wind_speed_kt"], rows_for, zipped=zipped)


@router.get("/nws-obs/csv")
async def admin_nws_obs_csv(
    _: str = Depends(require_admin),
    days: int = Query(default=14, ge=1, le=60),
    zipped: bool = Query(default=False),
    since: Optional[date_cls] = Query(default=None, description="Only observations from this day (UTC) on; overrides `days`"),
):
    """Every recorded weather.gov observation of the US stations: the
    five-minute readings and the hourly METARs, with the city they belong to."""
    from app.nwsobs.models import NwsObservation
    from app.utils.csv_stream import stream_csv, stream_rows_by_day

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    if since is not None:
        cutoff = max(datetime(since.year, since.month, since.day, tzinfo=timezone.utc),
                     now - timedelta(days=60))
    city_of = {}

    async def rows_for(session):
        for icao, name in (await session.execute(select(City.primary_icao, City.name))).all():
            city_of.setdefault((icao or "").upper(), name)
        async for o in stream_rows_by_day(session, select(NwsObservation),
                                          NwsObservation.observed_at, cutoff,
                                          now + timedelta(minutes=1)):
            o = o[0]
            yield {"observed_at": o.observed_at.isoformat(), "icao": o.icao,
                   "city": city_of.get(o.icao, ""),
                   "temperature_c": "" if o.temperature_c is None else round(o.temperature_c, 2),
                   "is_metar": int(o.is_metar), "qc": o.qc or ""}

    return await stream_csv("nws_obs.csv",
                            ["observed_at", "icao", "city", "temperature_c", "is_metar", "qc"],
                            rows_for, zipped=zipped)


@router.get("/prices/csv")
async def admin_prices_csv(
    _: str = Depends(require_admin),
    days: int = Query(default=7, ge=1, le=45),
    zipped: bool = Query(default=False),
    since: Optional[date_cls] = Query(default=None, description="Markets whose event date is on or after this day; overrides `days`"),
):
    """The stored price history (every change, polled every 5 minutes) of
    every market whose event date falls from `since` to three days ahead.

    Read market by market so each query rides the (outcome_id, timestamp)
    index — a time-range scan over market_prices would read the whole table."""
    from app.utils.csv_stream import stream_csv

    today = date_cls.today()
    start = since if since is not None else today - timedelta(days=days)
    start = max(start, today - timedelta(days=45))
    markets_q = (select(Market.id, Market.event_date, City.name)
                 .join(City, City.id == Market.city_id)
                 .where(Market.event_date >= start, Market.event_date <= today + timedelta(days=3))
                 .order_by(Market.event_date, Market.id))
    fields = ["timestamp", "city", "event_date", "market_id", "outcome_id", "bucket",
              "yes_price", "won"]

    async def rows_for(session):
        markets = (await session.execute(markets_q)).all()
        for market_id, event_date, city in markets:
            prices = (await session.execute(
                select(MarketPrice.timestamp, MarketPrice.outcome_id, MarketPrice.yes_price,
                       MarketOutcome.bucket_label, MarketOutcome.won)
                .join(MarketOutcome, MarketOutcome.id == MarketPrice.outcome_id)
                .where(MarketOutcome.market_id == market_id)
                .order_by(MarketPrice.outcome_id, MarketPrice.timestamp)
            )).all()
            for ts, outcome_id, yes_price, label, won in prices:
                yield {"timestamp": ts.isoformat(), "city": city,
                       "event_date": event_date.isoformat(), "market_id": market_id,
                       "outcome_id": outcome_id, "bucket": label,
                       "yes_price": float(yes_price), "won": "" if won is None else int(won)}

    return await stream_csv("prices.csv", fields, rows_for, zipped=zipped)


@router.get("/open-meteo/status")
async def admin_open_meteo_status(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Open-Meteo requests today against our budget, the plan per tier, and
    what the legacy jobs would have sent. From memory — no table scan."""
    from app.workers.open_meteo_job import status
    cities = (await db.execute(select(City).where(City.active == True))).scalars().all()
    return status(cities)


@router.get("/open-meteo/updates")
async def admin_open_meteo_updates(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    days: int = Query(default=3, ge=1, le=30),
):
    """When each model's numbers actually changed — the hours new runs land."""
    from app.workers.open_meteo_job import update_report
    return await update_report(db, days=days)


@router.get("/markets/duplicates")
async def admin_duplicate_markets(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    days: int = Query(default=10, ge=1, le=60),
):
    """Cities with more than one market on the same day — each with its
    question, Polymarket slug, bucket count and whether a price was ever
    collected. New York and London showed a second, never-priced 7-bucket
    market every day, which the shadow study then scored as if it were the
    city's own. Reads markets and outcomes; one indexed MAX per market for
    the last price."""
    since = date_cls.today() - timedelta(days=days)
    markets = (await db.execute(
        select(Market.id, Market.city_id, Market.event_date, Market.external_id,
               Market.question, Market.resolved)
        .where(Market.event_date >= since)
        .order_by(Market.event_date, Market.city_id, Market.id)
    )).all()
    groups: dict = {}
    for m in markets:
        groups.setdefault((m.city_id, m.event_date), []).append(m)
    dup = {k: v for k, v in groups.items() if len(v) > 1}
    city_names = dict((await db.execute(select(City.id, City.name))).all())
    out = []
    for (city_id, event_date), ms in sorted(dup.items(), key=lambda kv: (kv[0][1], city_names.get(kv[0][0], ""))):
        rows = []
        for m in ms:
            outcome_ids = [r[0] for r in (await db.execute(
                select(MarketOutcome.id).where(MarketOutcome.market_id == m.id))).all()]
            with_token = (await db.execute(
                select(func.count(MarketOutcome.id)).where(
                    MarketOutcome.market_id == m.id, MarketOutcome.token_id.isnot(None))
            )).scalar() or 0
            last_price = None
            if outcome_ids:
                last_price = (await db.execute(
                    select(func.max(MarketPrice.timestamp)).where(
                        MarketPrice.outcome_id.in_(outcome_ids))
                )).scalar()
            rows.append({
                "market_id": m.id, "question": m.question, "slug": m.external_id,
                "link": f"https://polymarket.com/event/{m.external_id}",
                "buckets": len(outcome_ids), "buckets_with_token": with_token,
                "last_price_at": last_price.isoformat() if last_price else None,
                "resolved": bool(m.resolved),
            })
        out.append({"city": city_names.get(city_id, str(city_id)),
                    "event_date": event_date.isoformat(), "markets": rows})
    return {"days": days, "city_days_with_several_markets": len(out), "groups": out}


@router.get("/shadow/v2-report")
async def admin_shadow_v2_report(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    since: date_cls = Query(default=date_cls(2026, 10, 5)),
):
    """Model v2 against live prices, on markets settled since `since` —
    next to the current model on the same rows."""
    from app.shadow.v2_report import v2_forward_report
    return await v2_forward_report(db, since)


@router.get("/research/city-performance")
async def admin_city_performance(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    since: date_cls = Query(default=date_cls(2026, 10, 4)),
):
    """Per-city results for trades detected on or after `since` — the
    forward test of whether a city really beats the price."""
    from app.research.performance import city_performance
    return await city_performance(db, since)


@router.get("/research/models-vs-actual.csv")
async def admin_models_vs_actual_csv(
    _: str = Depends(require_admin),
    days: int = Query(default=120, ge=7, le=400),
    zipped: bool = Query(default=False),
):
    """Every model's forecast (0-3 days ahead) beside the settled bucket and
    the METAR high, per city and day. City by city, so memory stays flat."""
    from app.research.models_vs_actual import fieldnames, rows
    from app.utils.csv_stream import stream_csv

    async def rows_for(session):
        async for r in rows(session, days):
            yield r

    return await stream_csv("models_vs_actual.csv", fieldnames(), rows_for, zipped=zipped)


@router.get("/intraday/peak-guard")
async def admin_peak_guard_report(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    days: int = Query(default=60, ge=1, le=365),
):
    """What the peak guard would have done: intraday opportunities since it
    started recording, split by whether it would have blocked the buy, with
    how the settled ones ended. Reads only the columns it needs."""
    from app.models.intraday import IntradayOpportunity
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (await db.execute(
        select(IntradayOpportunity.signals, IntradayOpportunity.virtual_status,
               IntradayOpportunity.virtual_pnl, IntradayOpportunity.outcome)
        .where(IntradayOpportunity.detected_at >= since)
    )).all()
    groups = {"would_block": [], "would_allow": [], "no_peak_data": []}
    for sig, vstatus, vpnl, outcome in rows:
        sig = sig or {}
        if "_peak_guard_would_block" not in sig:
            continue                      # recorded before the guard existed
        key = ("no_peak_data" if sig.get("_peak_passed_share") is None
               else "would_block" if sig.get("_peak_guard_would_block") else "would_allow")
        groups[key].append((vstatus, vpnl, outcome))

    def summary(items):
        alerts_settled = [(o or "").upper() for _, _, o in items if (o or "").upper() in ("WIN", "LOSS")]
        buys = [(s, p) for s, p, _ in items if s in ("win", "loss")]
        return {
            "opportunities": len(items),
            "alerts_settled": len(alerts_settled),
            "alert_win_rate": (round(sum(o == "WIN" for o in alerts_settled) / len(alerts_settled), 3)
                               if alerts_settled else None),
            "buys_settled": len(buys),
            "buy_win_rate": round(sum(s == "win" for s, _ in buys) / len(buys), 3) if buys else None,
            "buy_pnl": round(sum(float(p or 0) for _, p in buys), 2),
        }
    return {
        "enabled": bool(getattr(settings, "intraday_peak_guard_enabled", False)),
        "min_passed": float(getattr(settings, "intraday_peak_guard_min_passed", 0.5)),
        "days": days,
        **{k: summary(v) for k, v in groups.items()},
        "note": ("would_block = fewer than min_passed of the city's days that month had "
                 "peaked by the hour of the signal. While the guard is off these buys "
                 "still happen, so their results show what blocking them would have saved."),
    }


@router.get("/peaks")
async def admin_peaks(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    city: Optional[str] = Query(default=None),
):
    """When each city's daily high usually arrives, per month, and how often
    it has already passed by each hour. Record-only; trading does not read it."""
    from app.peaks.job import LAST_RUN
    from app.peaks.report import climatology
    out = await climatology(db, city_name=city)
    out["last_run"] = dict(LAST_RUN) or None
    return out


@router.get("/models/compare")
async def admin_models_compare(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    days_ahead: int = Query(default=1, ge=0, le=3),
):
    """Per city: which model lands in the winning bucket most often, including
    the record-only Open-Meteo models. Read-only; changes no weight."""
    from app.analyzers.model_compare import compare_models
    return await compare_models(db, days_ahead=days_ahead)


@router.get("/job-stats")
async def admin_job_stats(_: str = Depends(require_admin), reset: bool = Query(default=False)):
    """Where the CPU goes, per scheduled job.

    CPU is 38% of the bill at a steady ~0.39 vCPU. Wall time and CPU time are
    both reported because they point at different fixes: a job that waits on
    1,600 HTTP calls has large wall time and almost no CPU, while one doing
    Student-t maths over every bucket is the reverse.

    `reset=true` zeroes the counters so a change can be measured against a
    clean window instead of against the whole uptime.
    """
    from app.utils.jobstats import reset as _reset, snapshot
    out = snapshot()
    if reset:
        _reset()
        out["reset"] = True
    return out


@router.get("/suspension-report")
async def admin_suspension_report(
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    days: int = Query(default=180, ge=7, le=400),
):
    """Per-city view of what the auto-suspension rules currently see.

    Answers "why does this keep firing" with the actual numbers rather than a
    guess: each city's recent high-confidence settled record, its current loss
    streak, and whether it would trip either rule right now.

    It also reports how often the chronic rule would fire on a city that is
    performing normally. With a 10-trade window the standard error on a win
    rate is about 13 percentage points, so a 65% minimum sits roughly one
    standard error below a healthy city — and the rule is re-checked every
    time a trade settles. `false_alarm_pct` makes that concrete.
    """
    from app.analyzers.opportunity_detector import _suspension_verdict

    streak_threshold = int(getattr(settings, "suspension_consecutive_losses", 0))
    window_trades = int(getattr(settings, "suspension_window_trades", 0))
    min_win_rate = float(getattr(settings, "suspension_min_win_rate", 0.0))

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (await db.execute(
        select(Market.city_id, Opportunity.virtual_status, Opportunity.detected_at)
        .join(MarketOutcome, MarketOutcome.id == Opportunity.outcome_id)
        .join(Market, Market.id == MarketOutcome.market_id)
        .where(
            Opportunity.virtual_status.in_(["win", "loss"]),
            Opportunity.confidence_score >= 90,
            Opportunity.detected_at >= cutoff,
        )
        .order_by(Opportunity.detected_at.desc())
    )).all()

    by_city: dict[int, list[str]] = {}
    for city_id, status, _ts in rows:
        by_city.setdefault(city_id, []).append(status)

    cities = (await db.execute(select(City).order_by(City.name))).scalars().all()
    out = []
    overall_wins = overall_n = 0
    for c in cities:
        statuses = by_city.get(c.id, [])
        overall_wins += sum(1 for s in statuses if s == "win")
        overall_n += len(statuses)

        streak = 0
        for s in statuses:
            if s != "loss":
                break
            streak += 1

        window = statuses[:window_trades] if window_trades > 0 else []
        wins = sum(1 for s in window if s == "win")
        rate = (wins / len(window)) if window else None

        out.append({
            "city": c.name,
            "city_id": c.id,
            "settled_high_conf": len(statuses),
            "current_loss_streak": streak,
            "window_wins": wins if window else None,
            "window_size": len(window),
            "window_win_rate": round(rate, 3) if rate is not None else None,
            "would_suspend_now": _suspension_verdict(
                statuses, streak_threshold, window_trades, min_win_rate
            ),
            "suspended_until": c.suspended_until.isoformat() if c.suspended_until else None,
            "suspension_reason": c.suspension_reason,
            "blacklisted": bool(getattr(c, "blacklisted", False)),
        })

    baseline = (overall_wins / overall_n) if overall_n else None
    return {
        "window_days": days,
        "rules": {
            "enabled": bool(getattr(settings, "suspension_enabled", True)),
            "consecutive_losses": streak_threshold,
            "window_trades": window_trades,
            "min_win_rate": min_win_rate,
            "suspension_days": int(getattr(settings, "suspension_days", 7)),
        },
        "fleet_win_rate": round(baseline, 3) if baseline is not None else None,
        "fleet_settled": overall_n,
        "false_alarm_pct": _chronic_false_alarm_pct(
            baseline, window_trades, min_win_rate
        ),
        "cities": out,
    }


def _chronic_false_alarm_pct(
    baseline: Optional[float], window: int, min_rate: float
) -> Optional[float]:
    """Chance a city performing AT the fleet average still trips the chronic
    rule, from the binomial distribution. This is the false-alarm rate per
    evaluation — and the rule is evaluated every time a trade settles, so the
    chance of eventually tripping is far higher than this single number.
    """
    if not baseline or window <= 0 or not (0 < min_rate <= 1):
        return None
    from math import comb
    needed = int(min_rate * window)          # wins strictly below this trips
    if needed * 1.0 == min_rate * window:
        needed -= 1                          # exact boundary is NOT below
    p = sum(
        comb(window, k) * baseline**k * (1 - baseline) ** (window - k)
        for k in range(0, max(needed, -1) + 1)
    )
    return round(p * 100, 1)


@router.get("/settings")
async def admin_get_settings(_: str = Depends(require_admin)):
    return {
        "min_confidence_for_alert": settings.min_confidence_for_alert,
        "min_edge_for_alert": settings.min_edge_for_alert,
        "max_days_ahead_for_alert": settings.max_days_ahead_for_alert,
        "min_confidence_alert_near": settings.min_confidence_alert_near,
        "min_confidence_alert_far": settings.min_confidence_alert_far,
        "min_confidence_buy_near": settings.min_confidence_buy_near,
        "min_confidence_buy_far": settings.min_confidence_buy_far,
        "min_confidence_beta_alert": settings.min_confidence_beta_alert,
        "min_confidence_beta_buy": getattr(settings, "min_confidence_beta_buy", 0.85),
        "suspension_enabled": getattr(settings, "suspension_enabled", True),
        "suspension_consecutive_losses": settings.suspension_consecutive_losses,
        "suspension_window_trades": settings.suspension_window_trades,
        "suspension_min_win_rate": settings.suspension_min_win_rate,
        "suspension_days": settings.suspension_days,
        "shadow_enabled": getattr(settings, "shadow_enabled", True),
        "shadow_alert_mode": getattr(settings, "shadow_alert_mode", "summary"),
        "intraday_min_entry_cost": getattr(settings, "intraday_min_entry_cost", 0.70),
        "intraday_peak_guard_enabled": getattr(settings, "intraday_peak_guard_enabled", False),
        "nws_obs_enabled": getattr(settings, "nws_obs_enabled", True),
        "nearby_obs_enabled": getattr(settings, "nearby_obs_enabled", True),
        "nearby_paper_enabled": getattr(settings, "nearby_paper_enabled", True),
        "nearby_alerts_enabled": getattr(settings, "nearby_alerts_enabled", True),
        "realtrack_enabled": getattr(settings, "realtrack_enabled", True),
        "realtrack_alerts_enabled": getattr(settings, "realtrack_alerts_enabled", True),
        "realtrack_min_confidence": getattr(settings, "realtrack_min_confidence", 0.91),
        "realtrack_max_days_ahead": getattr(settings, "realtrack_max_days_ahead", 0),
        "realtrack_start_local_hour": getattr(settings, "realtrack_start_local_hour", 0),
        "intraday_peak_guard_min_passed": getattr(settings, "intraday_peak_guard_min_passed", 0.5),
        "model_fetch_mode": getattr(settings, "model_fetch_mode", "batched"),
        "open_meteo_extra_models": getattr(settings, "open_meteo_extra_models", ""),
        "open_meteo_hrrr_half_hourly": getattr(settings, "open_meteo_hrrr_half_hourly", True),
        "open_meteo_probe_enabled": getattr(settings, "open_meteo_probe_enabled", True),
        "metar_fetch_interval": settings.metar_fetch_interval,
        "polymarket_fetch_interval": settings.polymarket_fetch_interval,
        "analyzer_run_interval": settings.analyzer_run_interval,
        "alert_dedup_minutes": settings.alert_dedup_minutes,
        "app_env": settings.app_env,
    }


def _validate_unit(value: float, name: str) -> None:
    if not (0.0 <= value <= 1.0):
        raise HTTPException(400, f"{name} must be in [0.0, 1.0]")


@router.patch("/settings")
async def admin_set_settings(
    payload: SettingsIn,
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    from app.utils.settings_store import save_setting_override

    changed: dict = {}

    if payload.min_confidence_for_alert is not None:
        if not (0 <= payload.min_confidence_for_alert <= 100):
            raise HTTPException(400, "min_confidence_for_alert must be 0-100")
        changed["min_confidence_for_alert"] = payload.min_confidence_for_alert
    if payload.min_edge_for_alert is not None:
        if not (0.0 <= payload.min_edge_for_alert <= 1.0):
            raise HTTPException(400, "min_edge_for_alert must be 0.0-1.0")
        changed["min_edge_for_alert"] = payload.min_edge_for_alert
    if payload.max_days_ahead_for_alert is not None:
        if not (0 <= payload.max_days_ahead_for_alert <= 14):
            raise HTTPException(400, "max_days_ahead_for_alert must be 0-14")
        changed["max_days_ahead_for_alert"] = payload.max_days_ahead_for_alert
    for unit_key in (
        "min_confidence_alert_near", "min_confidence_alert_far",
        "min_confidence_buy_near", "min_confidence_buy_far",
        "min_confidence_beta_alert", "min_confidence_beta_buy",
    ):
        val = getattr(payload, unit_key, None)
        if val is not None:
            _validate_unit(val, unit_key)
            changed[unit_key] = val

    # ── Auto-suspension ───────────────────────────────────────────────────
    if payload.suspension_enabled is not None:
        changed["suspension_enabled"] = bool(payload.suspension_enabled)
    if payload.suspension_consecutive_losses is not None:
        if not (0 <= payload.suspension_consecutive_losses <= 50):
            raise HTTPException(400, "suspension_consecutive_losses must be 0-50 (0 disables)")
        changed["suspension_consecutive_losses"] = payload.suspension_consecutive_losses
    if payload.suspension_window_trades is not None:
        # 0 disables. Anything from 1-4 is noise dressed up as a rule, so the
        # smallest real window is 5; the ceiling keeps the lookback query cheap.
        w = payload.suspension_window_trades
        if w != 0 and not (5 <= w <= 200):
            raise HTTPException(400, "suspension_window_trades must be 0 (off) or 5-200")
        changed["suspension_window_trades"] = w
    if payload.suspension_min_win_rate is not None:
        _validate_unit(payload.suspension_min_win_rate, "suspension_min_win_rate")
        changed["suspension_min_win_rate"] = payload.suspension_min_win_rate
    if payload.suspension_days is not None:
        if not (1 <= payload.suspension_days <= 90):
            raise HTTPException(400, "suspension_days must be 1-90")
        changed["suspension_days"] = payload.suspension_days

    # ── Shadow study ──────────────────────────────────────────────────────
    if payload.shadow_enabled is not None:
        changed["shadow_enabled"] = bool(payload.shadow_enabled)
    if payload.shadow_alert_mode is not None:
        from app.shadow.snapshot import ALERT_MODES
        if payload.shadow_alert_mode not in ALERT_MODES:
            raise HTTPException(400, f"shadow_alert_mode must be one of {ALERT_MODES}")
        changed["shadow_alert_mode"] = payload.shadow_alert_mode
    if payload.intraday_min_entry_cost is not None:
        _validate_unit(payload.intraday_min_entry_cost, "intraday_min_entry_cost")
        changed["intraday_min_entry_cost"] = payload.intraday_min_entry_cost
    if payload.intraday_peak_guard_enabled is not None:
        changed["intraday_peak_guard_enabled"] = bool(payload.intraday_peak_guard_enabled)
    if payload.intraday_peak_guard_min_passed is not None:
        _validate_unit(payload.intraday_peak_guard_min_passed, "intraday_peak_guard_min_passed")
        changed["intraday_peak_guard_min_passed"] = payload.intraday_peak_guard_min_passed

    # ── Open-Meteo ────────────────────────────────────────────────────────
    if payload.model_fetch_mode is not None:
        from app.workers.open_meteo_job import MODES
        if payload.model_fetch_mode not in MODES:
            raise HTTPException(400, f"model_fetch_mode must be one of {MODES}")
        changed["model_fetch_mode"] = payload.model_fetch_mode
    if payload.open_meteo_extra_models is not None:
        names = [m.strip() for m in payload.open_meteo_extra_models.split(",") if m.strip()]
        if len(names) > 10 or any(not re.fullmatch(r"[a-z0-9_]{2,26}", m) for m in names):
            raise HTTPException(400, "open_meteo_extra_models: up to 10 Open-Meteo model ids, comma-separated")
        changed["open_meteo_extra_models"] = ",".join(names)
    for flag in ("open_meteo_hrrr_half_hourly", "open_meteo_probe_enabled", "nws_obs_enabled",
                 "nearby_obs_enabled", "nearby_paper_enabled", "nearby_alerts_enabled",
                 "realtrack_enabled", "realtrack_alerts_enabled"):
        val = getattr(payload, flag)
        if val is not None:
            changed[flag] = bool(val)
    if payload.realtrack_min_confidence is not None:
        if not (0.5 <= payload.realtrack_min_confidence <= 1.0):
            raise HTTPException(400, "realtrack_min_confidence must be 0.5-1.0")
        changed["realtrack_min_confidence"] = payload.realtrack_min_confidence
    if payload.realtrack_max_days_ahead is not None:
        if not (0 <= payload.realtrack_max_days_ahead <= 3):
            raise HTTPException(400, "realtrack_max_days_ahead must be 0-3")
        changed["realtrack_max_days_ahead"] = payload.realtrack_max_days_ahead
    if payload.realtrack_start_local_hour is not None:
        if not (0 <= payload.realtrack_start_local_hour <= 23):
            raise HTTPException(400, "realtrack_start_local_hour must be 0-23")
        changed["realtrack_start_local_hour"] = payload.realtrack_start_local_hour

    # Apply in-memory (immediate effect) AND persist (survives restart).
    for key, val in changed.items():
        setattr(settings, key, val)
        await save_setting_override(db, key, val)
    if settings.min_confidence_buy_near < settings.min_confidence_alert_near:
        logger.warning(
            f"min_confidence_buy_near ({settings.min_confidence_buy_near}) < "
            f"min_confidence_alert_near ({settings.min_confidence_alert_near}); "
            "buy will be clamped to alert at runtime."
        )
    if settings.min_confidence_buy_far < settings.min_confidence_alert_far:
        logger.warning(
            f"min_confidence_buy_far ({settings.min_confidence_buy_far}) < "
            f"min_confidence_alert_far ({settings.min_confidence_alert_far}); "
            "buy will be clamped to alert at runtime."
        )
    logger.info(
        f"Admin updated thresholds: min_conf={settings.min_confidence_for_alert} "
        f"min_edge={settings.min_edge_for_alert} "
        f"max_days_ahead={settings.max_days_ahead_for_alert} "
        f"alert(near/far)={settings.min_confidence_alert_near}/{settings.min_confidence_alert_far} "
        f"buy(near/far)={settings.min_confidence_buy_near}/{settings.min_confidence_buy_far}"
    )
    return {"ok": True}


@router.get("/logs")
async def admin_logs(
    _: str = Depends(require_admin),
    limit: int = Query(default=200, le=500),
    level: Optional[str] = Query(default=None),
):
    return {"logs": recent_logs(limit=limit, level=level)}


class DataPruneRequest(BaseModel):
    before_date: str
    tables: List[str]


@router.delete("/data/prune")
async def admin_prune_data(
    req: DataPruneRequest,
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    try:
        cutoff = datetime.fromisoformat(req.before_date).replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(400, f"Invalid date format: {req.before_date!r}. Use YYYY-MM-DD.")

    want_opps = "opportunities" in req.tables or "all" in req.tables
    want_alerts = "alerts" in req.tables or "all" in req.tables
    deleted: dict = {}

    if want_alerts:
        result = await db.execute(
            delete(Alert).where(Alert.sent_at < cutoff)
        )
        deleted["alerts"] = result.rowcount

    if want_opps:
        result = await db.execute(
            delete(Opportunity).where(Opportunity.detected_at < cutoff)
        )
        deleted["opportunities"] = result.rowcount

    await db.commit()
    logger.info(f"Admin pruned data before {req.before_date}: {deleted}")
    return {"deleted": deleted, "before": req.before_date}


# ── Virtual Exit Monitor endpoints ──────────────────────────────────────────────

@router.get("/virtual-exits")
async def admin_virtual_exits(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: str = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Return virtual exit records for the dashboard, newest first."""
    from app.models.virtual_exit import VirtualExit

    total_result = await db.execute(
        select(func.count()).select_from(VirtualExit)
    )
    total = total_result.scalar_one()

    rows_result = await db.execute(
        select(VirtualExit)
        .order_by(desc(VirtualExit.triggered_at))
        .limit(limit)
        .offset(offset)
    )
    rows = rows_result.scalars().all()

    # Enrich with opportunity + market context.
    items = []
    for row in rows:
        opp_result = await db.execute(
            select(Opportunity).where(Opportunity.id == row.opportunity_id)
        )
        opp = opp_result.scalar_one_or_none()
        city_name = None
        market_question = None
        bucket_label = None
        event_date = None
        market_url = None

        if opp is not None:
            outcome_result = await db.execute(
                select(MarketOutcome).where(MarketOutcome.id == opp.outcome_id)
            )
            outcome = outcome_result.scalar_one_or_none()
            if outcome is not None:
                market_result = await db.execute(
                    select(Market).where(Market.id == outcome.market_id)
                )
                market = market_result.scalar_one_or_none()
                if market is not None:
                    city_result = await db.execute(
                        select(City).where(City.id == market.city_id)
                    )
                    city = city_result.scalar_one_or_none()
                    city_name = city.name if city else None
                    market_question = market.question
                    event_date = market.event_date.isoformat() if market.event_date else None
                    market_url = (
                        f"https://polymarket.com/event/{market.external_id}"
                        if market.external_id else None
                    )
                bucket_label = outcome.bucket_label if outcome else None

        items.append({
            "id": row.id,
            "opportunity_id": row.opportunity_id,
            "triggered_at": row.triggered_at.isoformat() if row.triggered_at else None,
            "city_name": city_name,
            "market_question": market_question,
            "bucket_label": bucket_label,
            "event_date": event_date,
            "side": opp.side if opp else None,
            "estimator": (opp.estimator or "alpha") if opp else None,
            "entry_confidence": row.entry_confidence,
            "exit_confidence": row.exit_confidence,
            "forecast_shift_f": float(row.forecast_shift_f) if row.forecast_shift_f is not None else None,
            "trigger_reason": row.trigger_reason,
            "theoretical_exit_price": float(row.theoretical_exit_price) if row.theoretical_exit_price is not None else None,
            "entry_price": float(opp.virtual_entry_price) if opp and opp.virtual_entry_price is not None else None,
            "theoretical_pnl": float(row.theoretical_pnl) if row.theoretical_pnl is not None else None,
            "market_url": market_url,
        })

    return {"total": total, "items": items, "limit": limit, "offset": offset}


@router.post("/virtual-exits/run")
async def admin_run_exit_monitor(_: str = Depends(require_admin)):
    """Manually trigger the exit monitor job (runs in same process)."""
    from app.analyzers.exit_monitor import check_open_positions
    from app.bot.telegram_bot import send_exit_alert
    from sqlalchemy import select as sa_select
    from app.models.opportunity import Opportunity as _Opp

    triggered = 0
    async with AsyncSessionLocal() as db:
        try:
            exit_rows = await check_open_positions(db)
            for exit_row in exit_rows:
                opp_result = await db.execute(
                    sa_select(_Opp).where(_Opp.id == exit_row.opportunity_id)
                )
                opp = opp_result.scalar_one_or_none()
                if opp:
                    await send_exit_alert(exit_row, opp, db)
                    triggered += 1
        except Exception as e:
            logger.error(f"admin_run_exit_monitor: {e}", exc_info=True)
            raise HTTPException(500, f"Exit monitor failed: {e}")

    return {"ok": True, "exits_triggered": triggered}
