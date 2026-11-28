"""Settlement stations: the start-up seed and the one-time correction (R-2026-11-28e).

The seed used to overwrite `primary_icao` / `reference_icao` of its 12 cities on
every start-up, so each deploy put New York, Houston, Dallas and London back on
stations the market rules do not use, undoing every fix made on the admin
screen. These tests pin the two halves of the repair:

- the seed only inserts missing cities and fills empty fields — it never
  overwrites a value that is already set;
- migration 036 moves exactly the four rows that still hold a retired seed
  station to the rules' station, once, and clears Lucknow's bogus reference.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app.models.city import City
from app.utils.seed import CITIES as SEED
from app.utils.seed import seed_cities

MIGRATION = Path(__file__).resolve().parents[2] / "migrations" / "versions" / "036_settlement_stations.py"

#: The stations Polymarket's November 2026 rules name (RESEARCH.md R-2026-11-28b).
RULES = {"New York": "KLGA", "Houston": "KHOU", "Dallas": "KDAL", "London": "EGLC", "Moscow": "UUWW"}


def _row(name, primary, reference=None, slug=None, wu="https://www.wunderground.com/history/daily/X/" + "AAAA",
         tz="America/Chicago", lat=1.0, lon=2.0):
    return City(name=name, polymarket_slug=slug or name.lower().replace(" ", "-"), primary_icao=primary,
                reference_icao=reference, wunderground_url=wu, timezone=tz, nws_lat=lat, nws_lon=lon,
                active=True)


async def _get(db, name) -> City:
    return (await db.execute(select(City).where(City.name == name))).scalar_one()


# ── the seed ────────────────────────────────────────────────────────────────

class TestSeedNeverOverwrites:
    async def test_an_admin_station_survives_a_restart(self, sqlite_db):
        """The bug: a station fixed on the admin screen was reverted by the next
        deploy. Fails on the old seed (it rewrote primary and reference)."""
        sqlite_db.add(_row("Houston", "KXYZ", "KABC", slug="houston"))
        await sqlite_db.commit()

        await seed_cities(sqlite_db)

        h = await _get(sqlite_db, "Houston")
        assert (h.primary_icao, h.reference_icao) == ("KXYZ", "KABC")

    async def test_slug_url_and_coordinates_are_not_overwritten_either(self, sqlite_db):
        sqlite_db.add(_row("Seattle", "KSEA", "KBFI", slug="seattle-custom",
                           wu="https://www.wunderground.com/history/daily/us/wa/seattle/KSEA", lat=47.0, lon=-122.0))
        await sqlite_db.commit()

        await seed_cities(sqlite_db)

        s = await _get(sqlite_db, "Seattle")
        assert s.polymarket_slug == "seattle-custom"
        assert s.wunderground_url.endswith("/KSEA")
        assert (float(s.nws_lat), float(s.nws_lon)) == (47.0, -122.0)

    async def test_empty_fields_are_still_filled(self, sqlite_db):
        sqlite_db.add(City(name="Miami", polymarket_slug=None, primary_icao="KMIA", reference_icao=None,
                           wunderground_url="", timezone="America/New_York", nws_lat=None, nws_lon=None))
        await sqlite_db.commit()

        await seed_cities(sqlite_db)

        m = await _get(sqlite_db, "Miami")
        assert m.polymarket_slug == "miami"
        assert m.reference_icao == "KFLL"
        assert m.wunderground_url.endswith("/KMIA")
        assert m.nws_lat is not None and m.nws_lon is not None

    async def test_a_second_run_changes_nothing(self, sqlite_db):
        await seed_cities(sqlite_db)
        again = await seed_cities(sqlite_db)
        assert again == {"added": 0, "updated": 0, "unchanged": len(SEED)}


class TestSeedValues:
    def test_the_seed_names_the_rules_stations(self):
        by_name = {c[0]: c for c in SEED}
        for name, icao in RULES.items():
            assert by_name[name][2] == icao, f"{name} must seed {icao}"
            assert by_name[name][4].endswith("/" + icao), f"{name}'s Wunderground URL must name {icao}"

    async def test_a_fresh_database_gets_moscow_and_the_right_stations(self, sqlite_db):
        summary = await seed_cities(sqlite_db)
        assert summary["added"] == len(SEED)
        moscow = await _get(sqlite_db, "Moscow")
        assert (moscow.primary_icao, moscow.polymarket_slug, moscow.timezone) == ("UUWW", "moscow", "Europe/Moscow")
        assert moscow.reference_icao is None
        for name, icao in RULES.items():
            assert (await _get(sqlite_db, name)).primary_icao == icao

    async def test_moscow_starts_cautious_until_it_has_history(self, sqlite_db):
        await seed_cities(sqlite_db)
        moscow = await _get(sqlite_db, "Moscow")
        assert moscow.active is True, "it alerts"
        assert moscow.blacklisted is True, "no virtual positions yet"
        assert moscow.intraday_enabled is False, "no intraday yet"
        austin = await _get(sqlite_db, "Austin")
        assert (austin.blacklisted, austin.intraday_enabled) == (False, True), "other cities are unaffected"

    async def test_turning_moscow_on_survives_a_restart(self, sqlite_db):
        await seed_cities(sqlite_db)
        moscow = await _get(sqlite_db, "Moscow")
        moscow.blacklisted, moscow.intraday_enabled = False, True
        await sqlite_db.commit()
        await seed_cities(sqlite_db)
        moscow = await _get(sqlite_db, "Moscow")
        assert (moscow.blacklisted, moscow.intraday_enabled) == (False, True)

    async def test_moscow_is_added_next_to_existing_cities(self, sqlite_db):
        sqlite_db.add(_row("Austin", "KAUS", "KEDC", slug="austin"))
        await sqlite_db.commit()
        summary = await seed_cities(sqlite_db)
        assert summary["added"] == len(SEED) - 1
        assert (await _get(sqlite_db, "Moscow")).primary_icao == "UUWW"


# ── migration 036: the one-time correction ──────────────────────────────────

def _migration():
    spec = importlib.util.spec_from_file_location("m036", MIGRATION)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def _apply(db):
    for stmt in _migration().STATEMENTS:
        await db.execute(text(stmt))
    await db.commit()


LIVE_BEFORE = [  # as on the owner's screenshot of 28.11
    ("New York", "KNYC", "KLGA", "https://www.wunderground.com/history/daily/us/ny/new-york-city/KNYC"),
    ("Houston", "KIAH", "KHOU", "https://www.wunderground.com/history/daily/us/tx/houston/KIAH"),
    ("Dallas", "KDFW", "KDAL", "https://www.wunderground.com/history/daily/us/tx/dallas/KDFW"),
    ("London", "EGLL", "EGKK", "https://www.wunderground.com/history/daily/gb/england/heathrow/EGLL"),
    ("Lucknow", "VILK", "ICAO", "https://www.wunderground.com/history/daily/in/lucknow/VILK"),
    ("Seattle", "KSEA", "KBFI", "https://www.wunderground.com/history/daily/us/wa/seattle/KSEA"),
]
AFTER = {
    "New York": ("KLGA", "KNYC"), "Houston": ("KHOU", "KIAH"), "Dallas": ("KDAL", "KDFW"),
    "London": ("EGLC", "EGLL"), "Lucknow": ("VILK", None), "Seattle": ("KSEA", "KBFI"),
}


class TestMigration036:
    async def _live(self, db):
        for name, p, r, wu in LIVE_BEFORE:
            db.add(_row(name, p, r, wu=wu))
        await db.commit()

    async def test_moves_the_four_cities_and_clears_lucknow(self, sqlite_db):
        await self._live(sqlite_db)
        await _apply(sqlite_db)
        for name, (p, r) in AFTER.items():
            c = await _get(sqlite_db, name)
            assert (c.primary_icao, c.reference_icao) == (p, r), name
            assert c.wunderground_url.endswith("/" + p), f"{name}: the Wunderground URL must follow the station"

    async def test_keeps_the_wunderground_path_and_changes_only_the_code(self, sqlite_db):
        await self._live(sqlite_db)
        await _apply(sqlite_db)
        h = await _get(sqlite_db, "Houston")
        assert h.wunderground_url == "https://www.wunderground.com/history/daily/us/tx/houston/KHOU"

    async def test_london_gets_the_seed_url_not_a_heathrow_path(self, sqlite_db):
        await self._live(sqlite_db)
        await _apply(sqlite_db)
        seed_url = {c[0]: c[4] for c in SEED}["London"]
        assert (await _get(sqlite_db, "London")).wunderground_url == seed_url

    async def test_running_it_twice_changes_nothing_more(self, sqlite_db):
        await self._live(sqlite_db)
        await _apply(sqlite_db)
        await _apply(sqlite_db)
        for name, (p, r) in AFTER.items():
            c = await _get(sqlite_db, name)
            assert (c.primary_icao, c.reference_icao) == (p, r), name

    async def test_a_row_already_changed_by_hand_is_left_alone(self, sqlite_db):
        sqlite_db.add(_row("London", "EGLC", "EGKK", wu="https://www.wunderground.com/history/daily/gb/london/EGLC"))
        sqlite_db.add(_row("Houston", "KSGR", "KHOU", wu="https://www.wunderground.com/history/daily/us/tx/sugar/KSGR"))
        await sqlite_db.commit()
        await _apply(sqlite_db)
        assert ((await _get(sqlite_db, "London")).reference_icao) == "EGKK"
        h = await _get(sqlite_db, "Houston")
        assert (h.primary_icao, h.wunderground_url[-4:]) == ("KSGR", "KSGR")

    async def test_a_url_already_on_the_new_station_is_kept(self, sqlite_db):
        url = "https://www.wunderground.com/history/daily/us/ny/new-york-city/KLGA"
        sqlite_db.add(_row("New York", "KNYC", "KLGA", wu=url))
        await sqlite_db.commit()
        await _apply(sqlite_db)
        ny = await _get(sqlite_db, "New York")
        assert (ny.primary_icao, ny.wunderground_url) == ("KLGA", url)

    async def test_an_unrecognised_url_falls_back_to_the_short_form(self, sqlite_db):
        sqlite_db.add(_row("Dallas", "KDFW", "KDAL", wu="https://example.invalid/whatever"))
        await sqlite_db.commit()
        await _apply(sqlite_db)
        assert (await _get(sqlite_db, "Dallas")).wunderground_url == \
            "https://www.wunderground.com/history/daily/KDAL"

    def test_the_chain_follows_035(self):
        m = _migration()
        assert (m.revision, m.down_revision) == ("036_settlement_stations", "035_realtrack_buys")


@pytest.mark.parametrize("icao,slug", [("EGLC", "london"), ("KDAL", "dallas"), ("KLGA", "nyc"),
                                       ("KHOU", "houston"), ("UUWW", "moscow")])
def test_discovery_maps_the_rules_station_to_its_city(icao, slug):
    from app.workers.jobs import POLYMARKET_ICAO_TO_CITY_SLUG
    assert POLYMARKET_ICAO_TO_CITY_SLUG[icao] == slug
