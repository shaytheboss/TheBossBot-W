"""Persistence layer for runtime-adjustable settings.

The admin Settings tab mutates the in-memory `settings` object so changes take
effect immediately — but before this module existed they were lost on every
restart/deploy, silently reverting thresholds to config defaults. Now:

  - save_setting_override() upserts the value into the app_settings table.
  - load_setting_overrides() is called once at startup (before the scheduler
    starts) and re-applies every stored override onto the settings object.

Only keys in PERSISTABLE_KEYS are accepted, so a corrupted row can never
overwrite arbitrary attributes (API keys, DB URLs, etc.).
"""
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.app_setting import AppSetting

logger = logging.getLogger(__name__)

# Runtime-tunable keys only. Everything else stays env/config-driven.
PERSISTABLE_KEYS: frozenset = frozenset({
    "min_confidence_for_alert",
    "min_edge_for_alert",
    "max_days_ahead_for_alert",
    "min_confidence_alert_near",
    "min_confidence_alert_far",
    "min_confidence_buy_near",
    "min_confidence_buy_far",
    "min_confidence_beta_alert",
    "min_confidence_beta_buy",
    # Auto-suspension. Tunable at runtime because the defaults fire far more
    # often than intended: a 10-trade window carries ~13pp of standard error,
    # so a 65% minimum sits about one standard error below a healthy city.
    "suspension_enabled",
    "suspension_consecutive_losses",
    "suspension_window_trades",
    "suspension_min_win_rate",
    "suspension_days",
    # Shadow study — research switches, safe to flip at runtime.
    "shadow_enabled",
    "shadow_alert_mode",
    # Intraday buy guard — measured, and switchable off from the screen.
    "intraday_min_entry_cost",
    "intraday_peak_guard_enabled",
    "intraday_peak_guard_min_passed",
    # Open-Meteo fetch mode — the rollback switch for the batched fetcher.
    "model_fetch_mode",
    "open_meteo_extra_models",
    "open_meteo_hrrr_half_hourly",
    "open_meteo_probe_enabled",
    # Research collectors and the nearby-station paper test — switchable from
    # the screen so they can be turned off without a deploy.
    "nws_obs_enabled",
    "nearby_obs_enabled",
    "nearby_paper_enabled",
    "nearby_alerts_enabled",
    # The real track (app/realtrack/).
    "realtrack_enabled",
    "realtrack_alerts_enabled",
    "realtrack_min_confidence",
    "realtrack_max_days_ahead",
    "realtrack_start_local_hour",
})


async def save_setting_override(db: AsyncSession, key: str, value: Any) -> bool:
    """Upsert one override. Returns False (and does nothing) for unknown keys."""
    if key not in PERSISTABLE_KEYS:
        logger.warning(f"settings_store: refusing to persist non-whitelisted key {key!r}")
        return False
    existing = await db.get(AppSetting, key)
    if existing is None:
        db.add(AppSetting(key=key, value=value))
    else:
        existing.value = value
    await db.commit()
    return True


async def load_setting_overrides(db: AsyncSession) -> int:
    """Apply all persisted overrides onto the in-memory settings object.

    Returns the number of overrides applied. Never raises — a failure to load
    must not prevent the app from starting with config defaults.
    """
    applied = 0
    try:
        result = await db.execute(select(AppSetting))
        for row in result.scalars().all():
            if row.key not in PERSISTABLE_KEYS:
                logger.warning(f"settings_store: skipping unknown persisted key {row.key!r}")
                continue
            try:
                setattr(settings, row.key, row.value)
                applied += 1
            except Exception as e:
                logger.error(f"settings_store: failed to apply {row.key!r}: {e}")
        if applied:
            logger.info(f"settings_store: applied {applied} persisted setting override(s)")
    except Exception as e:
        # Table may not exist yet (migration not run) — start with defaults.
        logger.warning(f"settings_store: could not load overrides (using defaults): {e}")
    return applied
