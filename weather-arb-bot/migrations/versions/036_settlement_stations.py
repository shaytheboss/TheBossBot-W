"""Move four cities to the station their market rules settle on, once.

Until 28.11.2026 the start-up seed rewrote primary_icao / reference_icao of its
cities on every deploy, so New York, Houston, Dallas and London kept returning
to stations the rules do not use (RESEARCH.md R-2026-11-28e). On November's
events those stations gave the settled bucket on 42% (KNYC), 58% (KIAH),
50% (KDFW) and 79% (EGLL) of days; the rules' stations on 100%.

The seed no longer overwrites anything; this migration makes the one-time
correction. Each UPDATE is guarded by the old value, so a row that was already
changed by hand is left alone, and running it twice changes nothing more. As
the admin screen's station fix does, the old primary becomes the reference (it
keeps being collected) and the Wunderground URL is rewritten to the same
station, keeping its country/city path.

Also clears Lucknow's reference_icao, which held the literal text "ICAO".

Plain SQL that runs on Postgres and SQLite: tests/unit/test_city_stations.py
runs STATEMENTS against SQLite.

Revision ID: 036_settlement_stations
Revises: 035_realtrack_buys
"""
import sqlalchemy as sa
from alembic import op

revision = "036_settlement_stations"
down_revision = "035_realtrack_buys"
branch_labels = None
depends_on = None

#: (city name, station it reads now, the rules' station, explicit Wunderground URL or None)
MOVES = (
    ("New York", "KNYC", "KLGA", None),
    ("Houston", "KIAH", "KHOU", None),
    ("Dallas", "KDFW", "KDAL", None),
    # London's old URL path names Heathrow (".../gb/england/heathrow/EGLL"); use
    # the same London City URL as the seed rather than ".../heathrow/EGLC".
    ("London", "EGLL", "EGLC", "https://www.wunderground.com/history/daily/gb/london/EGLC"),
)


def _move(name: str, old: str, new: str, url: str | None) -> str:
    # Only the trailing station code of the URL changes (".../KIAH" -> ".../KHOU");
    # a URL that already names the new station is kept as it is.
    wu = f"'{url}'" if url else (
        f"CASE WHEN wunderground_url LIKE '%/{new}' THEN wunderground_url "
        f"WHEN wunderground_url LIKE '%/{old}' "
        f"THEN substr(wunderground_url, 1, length(wunderground_url) - 4) || '{new}' "
        f"ELSE 'https://www.wunderground.com/history/daily/{new}' END"
    )
    return (
        f"UPDATE cities SET primary_icao = '{new}', reference_icao = '{old}', wunderground_url = {wu} "
        f"WHERE name = '{name}' AND primary_icao = '{old}'"
    )


STATEMENTS = [_move(*m) for m in MOVES] + [
    "UPDATE cities SET reference_icao = NULL WHERE reference_icao = 'ICAO'",
]


def upgrade():
    for stmt in STATEMENTS:
        op.execute(sa.text(stmt))


def downgrade():
    # Moving back would put the cities on stations the rules do not use.
    pass
