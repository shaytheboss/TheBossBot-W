"""Signal aggregator — collects all inputs for one city/market/outcome tuple.

Called once per outcome in the opportunity detector. Assembles a `signals` dict
that the probability estimator treats as a read-only snapshot of the world:

  Primary METAR    — latest hourly observation at the airport (temperature, dew point, wind)
  Reference METAR  — nearby secondary station (for sea/lake-breeze detection)
  METAR trend      — 3-hour rolling rate of temperature and dew-point change
  Forecasts        — one row per NWP source (GFS/ECMWF/HRRR/NWS/Tomorrow.io/Meteosource/ICON)
  GFS Ensemble     — 30 perturbed members + percentiles
  Station bias     — rolling 14-day airport-vs-NWP warm bias in °F
  PIREPs           — low-level pilot weather reports near the airport
  Market price     — latest Polymarket bid/ask for this outcome
  Price trend      — 60-min price direction

Keys prefixed with `_` (e.g. `_blend`, `_entry_cost`) are written BACK into the
signals dict by the opportunity detector after analysis — they carry display info
that the Telegram formatter reads when building the alert message.
"""
import logging
import math
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select, desc, func as sqlfunc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.metar import MetarObservation, routine_only
from app.models.forecast import Forecast
from app.models.pirep import Pirep
from app.models.market import MarketPrice, MarketOutcome
from app.utils.units import resolve_bucket_unit
from app.analyzers.bias_estimator import get_station_bias
# משקולות מודלים פר-עיר מהמאגר המנוהל (model_skill); נופל אוטומטית
# למנגנון החישוב הוותיק כשהטבלה עוד ריקה לעיר.
from app.analyzers.model_skill import get_skill_weights
from app.config import settings

logger = logging.getLogger(__name__)


def _c_bucket_to_f_int_range(
    bmin_c: Optional[int], bmax_c: Optional[int]
) -> tuple[Optional[int], Optional[int]]:
    """Return the integer-F approximation of a Celsius bucket for display."""
    if bmin_c is None and bmax_c is None:
        return None, None
    if bmin_c is not None:
        lo_exact = bmin_c * 9 / 5 + 32
        f_lo = math.ceil(lo_exact)
    else:
        f_lo = None
    if bmax_c is not None:
        hi_exclusive = (bmax_c + 1) * 9 / 5 + 32
        f_hi = math.ceil(hi_exclusive) - 1
    else:
        f_hi = None
    return f_lo, f_hi


class SignalAggregator:
    async def aggregate(
        self, db, city_id, primary_icao, reference_icao, outcome,
        forecast_date: Optional[date] = None,
        is_low_market: bool = False,
        city_lat: Optional[float] = None,
        city_lon: Optional[float] = None,
        city_tz: Optional[str] = None,
        onshore_wind_dir: Optional[int] = None,
    ) -> dict:
        signals = {}
        signals["primary_metar"] = await self._latest_metar(db, primary_icao)
        if reference_icao:
            signals["reference_metar"] = await self._latest_metar(db, reference_icao)
        signals["metar_trend"] = await self._metar_trend(db, primary_icao, hours=3)
        signals["metar_today_max_f"] = await self._today_max_temp(db, primary_icao, city_tz)
        signals["wunderground_forecast"] = await self._latest_forecast(db, city_id, "wunderground", forecast_date)
        signals["gfs_forecast"] = await self._latest_forecast(db, city_id, "gfs", forecast_date)
        signals["ecmwf_forecast"] = await self._latest_forecast(db, city_id, "ecmwf", forecast_date)
        signals["hrrr_forecast"] = await self._latest_forecast(db, city_id, "hrrr", forecast_date)
        signals["nws_forecast"] = await self._latest_forecast(db, city_id, "nws", forecast_date)
        signals["tomorrowio_forecast"] = await self._latest_forecast(db, city_id, "tomorrowio", forecast_date)
        signals["meteosource_forecast"] = await self._latest_forecast(db, city_id, "meteosource", forecast_date)
        signals["icon_forecast"] = await self._latest_forecast(db, city_id, "icon", forecast_date)
        signals["gfs_ensemble"] = await self._latest_forecast(db, city_id, "gfs_ensemble", forecast_date)
        signals["ecmwf_ensemble"] = await self._latest_forecast(db, city_id, "ecmwf_ensemble", forecast_date)
        signals["pireps"] = await self._recent_pireps(db, primary_icao, hours=2)
        signals["station_bias"] = await get_station_bias(
            db, city_id, primary_icao, tz_name=city_tz or "UTC"
        )
        # days_ahead = כמה ימים לפני יום האירוע אנחנו עכשיו — קובע איזו
        # שורת-דיוק לקחת מ-model_skill (0=אותו-יום, 1=יום מראש, ...).
        _today = date.today()
        _days_ahead = max(0, (forecast_date - _today).days) if forecast_date else 0
        signals["model_weights"] = await get_skill_weights(db, city_id, days_ahead=_days_ahead)
        # City-specific onshore (sea→land) wind bearing; None disables the
        # wind heuristics in the estimator and confidence scorer.
        signals["_onshore_wind_dir"] = onshore_wind_dir

        # Tell the probability estimator which global sources have no API key configured.
        # These are shown differently in alerts ("API key not configured") vs genuinely
        # missing data rows (which suggest a collector or data-freshness problem).
        unavailable_api: list[str] = []
        if not getattr(settings, "tomorrowio_api_key", ""):
            unavailable_api.append("tomorrowio_forecast")
        if not getattr(settings, "meteosource_api_key", ""):
            unavailable_api.append("meteosource_forecast")
        signals["_unavailable_api"] = unavailable_api
        signals["market_price"] = await self._latest_price(db, outcome.id)
        # price_trend is DELIBERATELY not computed here.
        #
        # _price_trend runs a 60-minute RANGE scan over market_prices (17.5M
        # rows) for EVERY outcome on EVERY analyzer run — ~800 outcomes x 288
        # runs/day ≈ 230,000 range queries per day against the largest table.
        # An exhaustive search of the repo shows nothing ever reads
        # signals["price_trend"]: no estimator, no detector, no formatter, no
        # template. It was pure cost with no consumer.
        #
        # The key is kept (as None) so the signals shape is unchanged for any
        # caller doing signals.get("price_trend"), and _price_trend() is kept
        # available should a consumer ever actually need it.
        signals["price_trend"] = None
        signals["is_low_market"] = is_low_market

        bucket_unit = resolve_bucket_unit(outcome)
        signals["_bucket_unit"] = bucket_unit
        signals["_bucket_native_min"] = outcome.bucket_min
        signals["_bucket_native_max"] = outcome.bucket_max

        if bucket_unit == "C":
            f_lo, f_hi = _c_bucket_to_f_int_range(outcome.bucket_min, outcome.bucket_max)
            signals["_bucket_min"] = f_lo
            signals["_bucket_max"] = f_hi
        else:
            signals["_bucket_min"] = outcome.bucket_min
            signals["_bucket_max"] = outcome.bucket_max

        signals["city_lat"] = city_lat
        signals["city_lon"] = city_lon
        return signals

    async def _latest_metar(self, db, icao):
        result = await db.execute(
            select(MetarObservation).where(MetarObservation.icao == icao)
            .order_by(desc(MetarObservation.observed_at)).limit(1)
        )
        row = result.scalar_one_or_none()
        if not row:
            return None
        return {
            "temperature_f": float(row.temperature_f) if row.temperature_f else None,
            "dew_point_f": float(row.dew_point_f) if row.dew_point_f else None,
            "humidity_pct": row.humidity_pct,
            "wind_direction": row.wind_direction,
            "wind_speed_kt": row.wind_speed_kt,
            "wind_gust_kt": row.wind_gust_kt,
            "pressure_hg": float(row.pressure_hg) if row.pressure_hg else None,
            "observed_at": row.observed_at.isoformat(),
        }

    async def _metar_trend(self, db, icao, hours=3):
        since = datetime.now(timezone.utc) - timedelta(hours=hours)
        result = await db.execute(
            select(MetarObservation)
            .where(MetarObservation.icao == icao, MetarObservation.observed_at >= since)
            .order_by(MetarObservation.observed_at)
        )
        rows = result.scalars().all()
        # Rate must be computed over the SAME rows the endpoint values come
        # from — pairing filtered temps with the unfiltered rows' timestamps
        # skews the rate whenever some observations are missing a temperature.
        temp_rows = [r for r in rows if r.temperature_f is not None]
        if len(temp_rows) < 2:
            return None
        temps = [float(r.temperature_f) for r in temp_rows]
        hours_span = (
            temp_rows[-1].observed_at - temp_rows[0].observed_at
        ).total_seconds() / 3600
        if hours_span == 0:
            return None
        temp_rate = (temps[-1] - temps[0]) / hours_span

        dew_rows = [r for r in rows if r.dew_point_f is not None]
        dew_rate = None
        if len(dew_rows) >= 2:
            dew_span = (
                dew_rows[-1].observed_at - dew_rows[0].observed_at
            ).total_seconds() / 3600
            if dew_span > 0:
                dew_rate = (
                    float(dew_rows[-1].dew_point_f) - float(dew_rows[0].dew_point_f)
                ) / dew_span
        return {
            "temp_rate_per_hour": round(temp_rate, 2),
            "dew_rate_per_hour": round(dew_rate, 2) if dew_rate is not None else None,
            "current_temp_f": temps[-1],
            "oldest_temp_f": temps[0],
            "span_hours": round(hours_span, 2),
        }

    async def _today_max_temp(self, db, icao, tz_name: Optional[str] = None) -> Optional[float]:
        """Running maximum of today's METAR observations with spike rejection.

        "Today" is the CITY'S LOCAL day (City.timezone) — a UTC day window
        includes the previous local evening for US cities, contaminating the
        running max with yesterday's late-afternoon warmth.

        A single erroneous METAR reading can spike the max by 10°F and lock a
        bucket incorrectly (Hong Kong incident: bad 32°C reading vs actual 29.3°C).
        Fetching all temperatures lets us discard the top value when it exceeds the
        2nd-highest by more than METAR_SPIKE_THRESHOLD_F — genuine intraday jumps
        of that magnitude are extremely rare.
        """
        import pytz
        METAR_SPIKE_THRESHOLD_F = 5.0
        try:
            tz = pytz.timezone(tz_name) if tz_name else pytz.utc
        except Exception:
            tz = pytz.utc
        now_local = datetime.now(tz)
        day_start_local = tz.localize(
            datetime(now_local.year, now_local.month, now_local.day)
        )
        day_start_utc = day_start_local.astimezone(timezone.utc)
        result = await db.execute(
            select(MetarObservation.temperature_f).where(
                MetarObservation.icao == icao,
                MetarObservation.observed_at >= day_start_utc,
                MetarObservation.temperature_f.isnot(None),
                routine_only(),          # SPECI does not count for settlement
            )
        )
        temps = sorted(
            [float(row[0]) for row in result.fetchall()],
            reverse=True,
        )
        if not temps:
            return None
        if len(temps) >= 2 and temps[0] - temps[1] > METAR_SPIKE_THRESHOLD_F:
            logger.warning(
                "METAR spike rejected for %s: top reading %.1f°F is %.1f°F above "
                "2nd-highest %.1f°F — using %.1f°F as today's max",
                icao, temps[0], temps[0] - temps[1], temps[1], temps[1],
            )
            return temps[1]
        return temps[0]

    async def _latest_forecast(self, db, city_id, source, forecast_date: Optional[date] = None):
        q = select(Forecast).where(Forecast.city_id == city_id, Forecast.source == source)
        if forecast_date is not None:
            q = q.where(Forecast.forecast_for_date == forecast_date)
        q = q.order_by(desc(Forecast.retrieved_at)).limit(1)
        result = await db.execute(q)
        row = result.scalar_one_or_none()
        if not row:
            return None
        out = {
            "predicted_high_f": row.predicted_high_f,
            "predicted_low_f": row.predicted_low_f,
            "conditions": row.conditions,
            "retrieved_at": row.retrieved_at.isoformat(),
        }
        if row.raw_data and isinstance(row.raw_data, dict):
            for k in ("ensemble_highs", "ensemble_lows", "ensemble_count",
                      "mean_high_f", "mean_low_f",
                      "p10_high_f", "p25_high_f", "p50_high_f", "p75_high_f", "p90_high_f",
                      "p10_low_f", "p25_low_f", "p50_low_f", "p75_low_f", "p90_low_f",
                      "used_lat", "used_lon",
                      "grid_id", "grid_x", "grid_y"):
                if k in row.raw_data:
                    out[k] = row.raw_data[k]
        return out

    async def _recent_pireps(self, db, icao, hours=2):
        since = datetime.now(timezone.utc) - timedelta(hours=hours)
        result = await db.execute(
            select(Pirep)
            .where(Pirep.near_icao == icao, Pirep.observed_at >= since)
            .order_by(desc(Pirep.observed_at)).limit(20)
        )
        rows = result.scalars().all()
        return [
            {
                "flight_level_ft": r.flight_level_ft,
                "temperature_c": float(r.temperature_c) if r.temperature_c else None,
                "wind_direction": r.wind_direction,
                "wind_speed_kt": r.wind_speed_kt,
                "turbulence": r.turbulence,
                "observed_at": r.observed_at.isoformat(),
            }
            for r in rows
        ]

    async def _latest_price(self, db, outcome_id):
        result = await db.execute(
            select(MarketPrice).where(MarketPrice.outcome_id == outcome_id)
            .order_by(desc(MarketPrice.timestamp)).limit(1)
        )
        row = result.scalar_one_or_none()
        if not row:
            return None
        return {
            "yes_price": float(row.yes_price),
            "no_price": float(row.no_price),
            "timestamp": row.timestamp.isoformat(),
        }

    async def _price_trend(self, db, outcome_id, minutes=60):
        since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        result = await db.execute(
            select(MarketPrice)
            .where(MarketPrice.outcome_id == outcome_id, MarketPrice.timestamp >= since)
            .order_by(MarketPrice.timestamp)
        )
        rows = result.scalars().all()
        if len(rows) < 2:
            return None
        oldest = float(rows[0].yes_price)
        newest = float(rows[-1].yes_price)
        return {
            "change": round(newest - oldest, 4),
            "oldest_price": oldest,
            "newest_price": newest,
            "num_ticks": len(rows),
        }
