import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert

from app.collectors.base import BaseCollector
from app.models.metar import MetarObservation
from app.utils.metar_parser import parse_metar_json

logger = logging.getLogger(__name__)

AVWX_METAR_URL = "https://aviationweather.gov/api/data/metar"
#: How far back each poll asks for reports (every one returned is stored).
RECENT_HOURS = 2


class MetarCollector(BaseCollector):
    name = "metar"

    async def collect(self, icao: str) -> Optional[dict]:
        """Fetch latest METAR for an ICAO station."""
        try:
            resp = await self._get(
                AVWX_METAR_URL,
                params={"ids": icao, "format": "json"},
            )
            data = resp.json()
            if not data:
                logger.warning(f"No METAR data returned for {icao}")
                return None
            record = data[0] if isinstance(data, list) else data
            return parse_metar_json(record)
        except Exception as e:
            logger.error(f"Failed to fetch METAR for {icao}: {e}")
            return None

    async def collect_and_store(self, icao: str, db: AsyncSession) -> Optional[dict]:
        """Fetch the last RECENT_HOURS of reports, store every one, return the newest.

        Storing only the newest report lost a routine METAR whenever a SPECI
        followed it within one 5-minute poll — and only routine reports count
        for settlement (app.models.metar.routine_only). (icao, observed_at) is
        unique, so a report already stored is skipped.
        """
        try:
            resp = await self._get(
                AVWX_METAR_URL,
                params={"ids": icao, "format": "json", "hours": RECENT_HOURS},
            )
            data = resp.json()
        except Exception as e:
            logger.error(f"Failed to fetch METAR for {icao}: {e}")
            return None
        records = [r for r in (data if isinstance(data, list) else [data] if data else []) if r]
        parsed_all = []
        for record in records:
            try:
                parsed_all.append(parse_metar_json(record))
            except Exception as e:
                logger.warning(f"Unparseable METAR for {icao} skipped: {e}")
        parsed_all = [p for p in parsed_all if p.get("observed_at") is not None]
        if not parsed_all:
            logger.warning(f"No METAR data returned for {icao}")
            return None

        stmt = (
            insert(MetarObservation)
            .values([
                dict(
                    icao=icao,
                    observed_at=p["observed_at"],
                    temperature_f=p.get("temperature_f"),
                    dew_point_f=p.get("dew_point_f"),
                    humidity_pct=p.get("humidity_pct"),
                    wind_direction=p.get("wind_direction"),
                    wind_speed_kt=p.get("wind_speed_kt"),
                    wind_gust_kt=p.get("wind_gust_kt"),
                    pressure_hg=p.get("pressure_hg"),
                    visibility_sm=p.get("visibility_sm"),
                    conditions=p.get("conditions"),
                    raw_metar=p.get("raw_metar"),
                )
                for p in parsed_all
            ])
            .on_conflict_do_nothing(constraint="uq_metar_icao_time")
        )
        await db.execute(stmt)
        await db.commit()
        latest = max(parsed_all, key=lambda p: p["observed_at"])
        logger.info(f"METAR stored for {icao}: {len(parsed_all)} report(s), newest {latest['observed_at']}")
        return latest
