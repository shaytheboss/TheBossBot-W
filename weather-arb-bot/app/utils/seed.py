"""City seed logic — called at startup and from the admin endpoint.

The seed INSERTS missing cities and FILLS empty fields. It never overwrites a
value that is already set: until 28.11.2026 it rewrote primary_icao and
reference_icao of these cities on every start-up, so each deploy reverted the
station fixes made on the admin screen and New York, Houston, Dallas and
London ran on stations the market rules do not use (RESEARCH.md
R-2026-11-28e). Station changes belong to the admin screen (station audit) or
to a one-time data migration (036), never to this file.
"""
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.models.city import City

logger = logging.getLogger(__name__)

# (name, polymarket_slug, primary_icao, reference_icao, wunderground_url, lat, lon, tz)
# primary_icao is the station the market rules settle on (checked against the
# November 2026 rules, R-2026-11-28b). New cities go at the END: test fixture
# ids follow this order.
CITIES = [
    ("Austin", "austin", "KAUS", "KEDC",
        "https://www.wunderground.com/history/daily/us/tx/austin/KAUS",
        30.1975, -97.6664, "America/Chicago"),
    ("London", "london", "EGLC", "EGLL",
        "https://www.wunderground.com/history/daily/gb/london/EGLC",
        51.5053, 0.0553, "Europe/London"),
    ("Dallas", "dallas", "KDAL", "KDFW",
        "https://www.wunderground.com/history/daily/us/tx/dallas/KDAL",
        32.8471, -96.8518, "America/Chicago"),
    ("Chicago", "chicago", "KORD", "KMDW",
        "https://www.wunderground.com/history/daily/us/il/chicago/KORD",
        41.9742, -87.9073, "America/Chicago"),
    ("Denver", "denver", "KDEN", "KAPA",
        "https://www.wunderground.com/history/daily/us/co/denver/KDEN",
        39.8561, -104.6737, "America/Denver"),
    # The rules settle New York on LaGuardia (KLGA), not Central Park (KNYC).
    ("New York", "nyc", "KLGA", "KNYC",
        "https://www.wunderground.com/history/daily/us/ny/new-york-city/KLGA",
        40.7769, -73.8740, "America/New_York"),
    ("Seattle", "seattle", "KSEA", "KBFI",
        "https://www.wunderground.com/history/daily/us/wa/seattle/KSEA",
        47.4502, -122.3088, "America/Los_Angeles"),
    ("Miami", "miami", "KMIA", "KFLL",
        "https://www.wunderground.com/history/daily/us/fl/miami/KMIA",
        25.7959, -80.2870, "America/New_York"),
    ("San Francisco", "san-francisco", "KSFO", "KOAK",
        "https://www.wunderground.com/history/daily/us/ca/san-francisco/KSFO",
        37.6188, -122.3750, "America/Los_Angeles"),
    ("Los Angeles", "los-angeles", "KLAX", "KVNY",
        "https://www.wunderground.com/history/daily/us/ca/los-angeles/KLAX",
        33.9425, -118.4081, "America/Los_Angeles"),
    ("Atlanta", "atlanta", "KATL", "KPDK",
        "https://www.wunderground.com/history/daily/us/ga/atlanta/KATL",
        33.6407, -84.4277, "America/New_York"),
    ("Houston", "houston", "KHOU", "KIAH",
        "https://www.wunderground.com/history/daily/us/tx/houston/KHOU",
        29.6454, -95.2789, "America/Chicago"),
    # Added 28.11.2026: Polymarket lists Moscow (Vnukovo, °C); the bot had no row.
    ("Moscow", "moscow", "UUWW", None,
        "https://www.wunderground.com/history/daily/ru/moscow/UUWW",
        55.5915, 37.2615, "Europe/Moscow"),
]

# Applied only when a city is INSERTED. Moscow starts cautious: it alerts, but
# opens no virtual positions and runs no intraday until it has history (no
# bias, model-skill or peak data yet; the bias needs 5 samples). Switch both on
# from the admin screen — the seed never touches an existing row.
NEW_CITY_FLAGS: dict[str, dict] = {
    "Moscow": {"blacklisted": True, "intraday_enabled": False},
}


async def seed_cities(db: AsyncSession | None = None) -> dict:
    """Insert missing seed cities and fill empty fields. Returns a summary dict.

    Existing values are never overwritten — see the module docstring.
    """
    added = updated = unchanged = 0

    async def _run(session: AsyncSession) -> None:
        nonlocal added, updated, unchanged
        for (name, slug, primary, reference, wu_url, lat, lon, tz) in CITIES:
            result = await session.execute(select(City).where(City.name == name))
            city = result.scalar_one_or_none()
            if city:
                changes = []
                if not city.polymarket_slug:
                    city.polymarket_slug = slug
                    changes.append(f"slug={slug}")
                if not city.primary_icao:
                    city.primary_icao = primary
                    changes.append(f"icao={primary}")
                elif city.primary_icao != primary:
                    # Reported, not changed: the admin screen owns the station.
                    logger.info(f"seed_cities: {name} reads {city.primary_icao}; the seed says "
                                f"{primary} — left as set")
                if not city.reference_icao and reference:
                    city.reference_icao = reference
                    changes.append(f"ref={reference}")
                if not city.wunderground_url:
                    city.wunderground_url = wu_url
                    changes.append("wu_url")
                if city.nws_lat is None:
                    city.nws_lat = lat
                    changes.append("lat")
                if city.nws_lon is None:
                    city.nws_lon = lon
                    changes.append("lon")
                if changes:
                    logger.info(f"seed_cities: filled {name}: {', '.join(changes)}")
                    updated += 1
                else:
                    unchanged += 1
            else:
                city = City(
                    name=name,
                    polymarket_slug=slug,
                    primary_icao=primary,
                    reference_icao=reference,
                    wunderground_url=wu_url,
                    nws_lat=lat,
                    nws_lon=lon,
                    timezone=tz,
                    active=True,
                    **NEW_CITY_FLAGS.get(name, {}),
                )
                session.add(city)
                logger.info(f"seed_cities: added {name} ({primary})")
                added += 1
        await session.commit()

    if db is not None:
        await _run(db)
    else:
        async with AsyncSessionLocal() as session:
            await _run(session)

    summary = {"added": added, "updated": updated, "unchanged": unchanged}
    logger.info(f"seed_cities complete: {summary}")
    return summary
