"""The bias is anchored on the settlement reading (R-2026-11-29b).

`get_station_bias` used to prefer a Wunderground-anchored bias ("Polymarket
resolves on WU"). The rules settle on routine METARs, so the bias is the
METAR bias (routine reports only since R-2026-11-29a) and the WU path is gone:
its "actual" was a regex on a scraped page, and after a station change it
measured the old station (the Challenger, C-2026-11-29b).

The function's query is Postgres-only, so FakeSession replays its rows.
"""
from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.analyzers.bias_estimator import DEFAULT_BIAS_F, MIN_SAMPLES, get_station_bias, overall_bias_f
from tests.mocks.db import FakeSession

YESTERDAY = date.today() - timedelta(days=1)


def _metar_rows(days, actual=70.0, predicted=68.0, sources=("gfs", "ecmwf")):
    return [SimpleNamespace(fc_date=YESTERDAY - timedelta(days=d), actual_max_f=actual, source=s,
                            predicted_f=predicted) for d in range(days) for s in sources]


def _wu_rows(days, wu_max=74.0, predicted=68.0, sources=("gfs", "ecmwf")):
    return [SimpleNamespace(fc_date=YESTERDAY - timedelta(days=d), wu_max_f=wu_max, source=s,
                            predicted_f=predicted) for d in range(days) for s in sources]


async def _bias(metar_rows, wu_rows=None):
    """The old code ran the METAR query, then the WU query; queue both so the old
    code sees WU rows (+6°F) on its second query and the new one never asks."""
    db = FakeSession([metar_rows, wu_rows if wu_rows is not None else []])
    out = await get_station_bias(db, city_id=1, icao="KORD", tz_name="America/Chicago")
    return out, db


async def test_the_metar_anchor_is_the_bias():
    """METAR says +2°F, Wunderground +6°F. The market settles on METAR.
    Fails on the old code, which returned the WU value (6.0)."""
    b, db = await _bias(_metar_rows(MIN_SAMPLES + 3), _wu_rows(MIN_SAMPLES + 3))
    assert b["bias_f"] == pytest.approx(2.0)
    assert b["is_default"] is False and "METAR" in b["notes"]
    assert db.pending == 1, "one query — the Wunderground query is gone"


async def test_a_short_metar_history_gets_the_default_not_wunderground():
    """London's shape on 29.11: no EGLC history yet, two weeks of Wunderground
    rows that mostly measured EGLL. The old code returned the WU value."""
    b, _ = await _bias(_metar_rows(MIN_SAMPLES - 2), _wu_rows(MIN_SAMPLES + 3))
    assert b["is_default"] is True and b["bias_f"] == pytest.approx(DEFAULT_BIAS_F)


async def test_no_data_gives_the_default():
    b, _ = await _bias([])
    assert b["is_default"] is True and b["bias_f"] == pytest.approx(DEFAULT_BIAS_F)


async def test_an_outlier_gives_the_default():
    b, _ = await _bias(_metar_rows(MIN_SAMPLES + 3, actual=80.0))     # +12°F
    assert b["is_default"] is True


async def test_per_source_biases_stay_metar_based():
    b, _ = await _bias(_metar_rows(MIN_SAMPLES + 3), _wu_rows(MIN_SAMPLES + 3))
    assert b["per_source"] == {"gfs": 2.0, "ecmwf": 2.0}


class TestOverallBias:
    def test_a_measured_zero_stays_zero(self):
        """`float(bias_f or 1.5)` turned 0.0 into +1.5°F."""
        assert overall_bias_f({"bias_f": 0.0}) == 0.0

    def test_missing_is_the_prior(self):
        assert overall_bias_f({}) == DEFAULT_BIAS_F
        assert overall_bias_f(None) == DEFAULT_BIAS_F

    def test_the_forecast_shift_uses_a_zero_bias(self):
        """Through a real caller: the per-source fallback in the daily model."""
        from app.analyzers.probability_estimator import _source_bias
        assert _source_bias({"bias_f": 0.0, "per_source": {}}, "gfs_forecast") == 0.0
