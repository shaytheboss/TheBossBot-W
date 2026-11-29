"""The overall bias is anchored on the settlement reading (R-2026-11-29b).

`get_station_bias` used to prefer a Wunderground-anchored bias ("Polymarket
resolves on WU"). The rules now settle on routine METARs — the METAR path, which
counts routine reports only since R-2026-11-29a — so that path is primary and
Wunderground is only a fallback when the METAR history is too short (a station
that just changed, e.g. London on 28.11).

The function runs two Postgres-only queries (METAR, then WU), so FakeSession
replays their rows in that order.
"""
from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.analyzers.bias_estimator import DEFAULT_BIAS_F, MIN_SAMPLES, get_station_bias
from tests.mocks.db import FakeSession

YESTERDAY = date.today() - timedelta(days=1)


def _metar_rows(days, actual=70.0, predicted=68.0, sources=("gfs", "ecmwf")):
    return [SimpleNamespace(fc_date=YESTERDAY - timedelta(days=d), actual_max_f=actual, source=s,
                            predicted_f=predicted) for d in range(days) for s in sources]


def _wu_rows(days, wu_max=74.0, predicted=68.0, sources=("gfs", "ecmwf")):
    return [SimpleNamespace(fc_date=YESTERDAY - timedelta(days=d), wu_max_f=wu_max, source=s,
                            predicted_f=predicted) for d in range(days) for s in sources]


async def _bias(metar_days, wu_days):
    db = FakeSession([_metar_rows(metar_days), _wu_rows(wu_days)])
    return await get_station_bias(db, city_id=1, icao="KORD", tz_name="America/Chicago")


async def test_the_metar_anchor_wins_when_both_have_enough_days():
    """METAR says +2°F, Wunderground +6°F. The market settles on METAR.
    Fails on the old code, which returned the WU value (6.0)."""
    b = await _bias(MIN_SAMPLES + 3, MIN_SAMPLES + 3)
    assert b["bias_f"] == pytest.approx(2.0)
    assert b["is_default"] is False
    assert "METAR" in b["notes"]


async def test_wunderground_is_the_fallback_for_a_short_metar_history():
    b = await _bias(MIN_SAMPLES - 2, MIN_SAMPLES + 3)
    assert b["bias_f"] == pytest.approx(6.0)
    assert "WU" in b["notes"] and "fallback" in b["notes"]


async def test_neither_long_enough_gives_the_default():
    b = await _bias(MIN_SAMPLES - 2, MIN_SAMPLES - 2)
    assert b["is_default"] is True and b["bias_f"] == pytest.approx(DEFAULT_BIAS_F)


async def test_per_source_biases_stay_metar_based():
    b = await _bias(MIN_SAMPLES + 3, MIN_SAMPLES + 3)
    assert b["per_source"] == {"gfs": 2.0, "ecmwf": 2.0}
