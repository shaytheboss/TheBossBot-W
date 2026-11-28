"""Seed the Polymarket weather cities listed in app/utils/seed.py.

Run once after migrations:
  python -m scripts.seed_cities

Idempotent — matches existing rows by NAME; inserts missing cities and fills
empty fields, never overwrites a value already set (stations are changed on
the admin screen or by a data migration).

On Railway, cities are seeded automatically at startup via app/utils/seed.py.
This script is for local one-off runs only.
"""
import asyncio
import logging

logging.basicConfig(level=logging.INFO)

from app.utils.seed import seed_cities

if __name__ == "__main__":
    asyncio.run(seed_cities())
