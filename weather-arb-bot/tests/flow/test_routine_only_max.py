"""The day's maximum counts routine METARs only (R-2026-11-28d).

The market rules settle on the highest temperature in routine METARs; "a report
whose line begins with SPECI is a special observation and does not count". On
Chicago 6.11.2026 a SPECI read 9.4°C between routine reports of 7.8 and 8.3°C:
counting it moved the day from the 46-47°F bucket (settled) to 48-49°F.

Each daily-max reader is driven through real SQL on SQLite with that shape: a
routine maximum of 8.3°C (46.94°F) and a SPECI of 9.4°C (48.92°F).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.models.metar import ROUTINE_ONLY_SQL, MetarObservation
from tests.mocks import weather_payloads as wx

ROUTINE_MAX_F = 46.9     # 8.3°C
SPECI_F = 48.9           # 9.4°C


def _f(c):
    return round(c * 9 / 5 + 32, 1)


def _obs(icao, at, temp_f, speci=False):
    kind = "SPECI" if speci else "METAR"
    return MetarObservation(icao=icao, observed_at=at, temperature_f=temp_f,
                            raw_metar=f"{kind} {icao} {at:%d%H%M}Z 22010KT 10SM BKN030 08/02 A3000")


async def _day(db, icao, base):
    """Routine 7.8°C, SPECI 9.4°C, routine 8.3°C — 40 minutes apart."""
    db.add_all([
        _obs(icao, base, _f(7.8)),
        _obs(icao, base + timedelta(minutes=45), SPECI_F, speci=True),
        _obs(icao, base + timedelta(minutes=60), ROUTINE_MAX_F),
    ])
    await db.commit()


class TestTodaysMax:
    async def test_the_running_max_ignores_a_speci(self, sqlite_db):
        from app.analyzers.signal_aggregator import SignalAggregator
        now = datetime.now(timezone.utc).replace(microsecond=0)
        await _day(sqlite_db, "KORD", now - timedelta(minutes=61))
        if (now - timedelta(minutes=61)).astimezone(ZoneInfo("America/Chicago")).date() != \
                now.astimezone(ZoneInfo("America/Chicago")).date():
            pytest.skip("the fixture straddles Chicago midnight")
        got = await SignalAggregator()._today_max_temp(sqlite_db, "KORD", "America/Chicago")
        assert got == pytest.approx(ROUTINE_MAX_F), "the SPECI (48.9°F) must not set the max"

    async def test_a_routine_report_still_raises_it(self, sqlite_db):
        from app.analyzers.signal_aggregator import SignalAggregator
        now = datetime.now(timezone.utc).replace(microsecond=0)
        sqlite_db.add_all([_obs("KORD", now - timedelta(minutes=2), _f(7.8)),
                           _obs("KORD", now - timedelta(minutes=1), SPECI_F)])
        await sqlite_db.commit()
        if (now - timedelta(minutes=2)).astimezone(ZoneInfo("America/Chicago")).date() != \
                now.astimezone(ZoneInfo("America/Chicago")).date():
            pytest.skip("the fixture straddles Chicago midnight")
        got = await SignalAggregator()._today_max_temp(sqlite_db, "KORD", "America/Chicago")
        assert got == pytest.approx(SPECI_F)


class TestMinutesSinceMax:
    async def test_counts_from_the_routine_max_not_the_speci(self, sqlite_db):
        from app.intraday.detector import _minutes_since_running_max
        tz = ZoneInfo("America/Chicago")
        base = datetime(2026, 11, 6, 18, 0, tzinfo=timezone.utc)          # 12:00 in Chicago
        await _day(sqlite_db, "KORD", base)
        now = base + timedelta(minutes=120)
        got = await _minutes_since_running_max(sqlite_db, "KORD", tz, now)
        assert got == pytest.approx(60.0), "the routine max was set 60 min ago (the SPECI 75 min ago)"


class TestPeaks:
    async def test_the_recorded_daily_high_is_the_routine_one(self, sqlite_db):
        from app.peaks.job import record_city
        from app.peaks.models import DailyPeak
        tz = ZoneInfo("America/Chicago")
        day = datetime(2026, 11, 6, tzinfo=tz)
        rows = [_obs("KORD", (day + timedelta(hours=h)).astimezone(timezone.utc), 40.0 + h * 0.1)
                for h in range(0, 13)]
        # 42.0°F: within the 5°F spike filter, so only the SPECI rule can drop it
        rows.append(_obs("KORD", (day + timedelta(hours=13, minutes=38)).astimezone(timezone.utc),
                         42.0, speci=True))
        sqlite_db.add_all(rows)
        await sqlite_db.commit()
        city = SimpleNamespace(id=7, timezone="America/Chicago", primary_icao="KORD")
        await record_city(sqlite_db, city, datetime(2026, 11, 7, 12, 0, tzinfo=timezone.utc))
        peak = (await sqlite_db.execute(select(DailyPeak).where(DailyPeak.local_date == day.date()))).scalar_one()
        assert float(peak.max_f) == pytest.approx(41.2), "the SPECI is not the day's high"


class TestBiasSql:
    def test_the_bias_query_counts_routine_reports_only(self):
        """The bias SQL is Postgres-only (AT TIME ZONE, INTERVAL) and cannot run on
        SQLite — so this pins the filter in its text."""
        import inspect

        from app.analyzers import bias_estimator
        assert ROUTINE_ONLY_SQL in inspect.getsource(bias_estimator)


class TestCollectorKeepsEveryRecentReport:
    async def test_a_routine_report_followed_by_a_speci_is_not_lost(self, http, sqlite_db):
        """The collector used to store only the newest report of each poll: a
        routine report followed within five minutes by a SPECI was never
        stored — and the routine one is the one that counts."""
        from app.collectors.metar_collector import MetarCollector
        t = datetime(2026, 11, 6, 19, 51, tzinfo=timezone.utc)
        routine = wx.metar_records("KORD", temp_c=8.3, observed=t, kind="METAR")[0]
        speci = wx.metar_records("KORD", temp_c=9.4, observed=t + timedelta(minutes=3), kind="SPECI")[0]
        http.add(wx.METAR, json=[speci, routine])                     # newest first, as served
        latest = await MetarCollector().collect_and_store("KORD", sqlite_db)
        assert http.param(wx.METAR, "hours") == "2"
        assert latest["temperature_f"] == pytest.approx(_f(9.4)), "signals still get the newest report"
        rows = (await sqlite_db.execute(select(MetarObservation).order_by(MetarObservation.observed_at))).scalars().all()
        assert [r.raw_metar.split()[0] for r in rows] == ["METAR", "SPECI"]

    async def test_a_second_poll_stores_nothing_twice(self, http, sqlite_db):
        from app.collectors.metar_collector import MetarCollector
        t = datetime(2026, 11, 6, 19, 51, tzinfo=timezone.utc)
        recs = [wx.metar_records("KORD", temp_c=8.3, observed=t - timedelta(hours=1))[0],
                wx.metar_records("KORD", temp_c=8.9, observed=t)[0]]
        http.add(wx.METAR, json=recs[::-1])
        await MetarCollector().collect_and_store("KORD", sqlite_db)
        await MetarCollector().collect_and_store("KORD", sqlite_db)
        rows = (await sqlite_db.execute(select(MetarObservation))).scalars().all()
        assert len(rows) == 2


class TestWundergroundNoLongerMovesTheDecision:
    """End to end through the real helpers: signals → observed_readings →
    estimate_intraday. Bucket 72-73°F, routine METAR max 73.0°F."""

    NOW = datetime(2026, 11, 29, 19, 0, tzinfo=timezone.utc)

    def _estimate(self, metar_max, wu_high=None):
        from app.intraday.detector import observed_readings
        from app.intraday.estimator import estimate_intraday
        signals = {"metar_today_max_f": metar_max, "primary_metar": {"temperature_f": 72.0}}
        if wu_high is not None:
            signals["wunderground_forecast"] = {"predicted_high_f": wu_high,
                                                "retrieved_at": (self.NOW - timedelta(minutes=20)).isoformat()}
        r = observed_readings(signals, self.NOW)
        return r, estimate_intraday(
            running_max_f=r["running_max"], current_temp_f=r["current_temp"], minutes_since_max=30.0,
            forecast_high_f=73.5, local_hour=14.0, bucket_min=72, bucket_max=73, bucket_unit="F",
            metar_max_f=r["metar_max"], wu_confirmed=r["wu_confirmed"])

    def test_a_wunderground_high_past_the_bucket_no_longer_kills_it(self):
        """Before: WU 75°F became the running max, WU-confirmed, and the bucket
        was declared impossible (a hard lock the NO side bought at 70-88¢).
        Now the bucket is judged on the routine METAR, 73.0°F: alive."""
        r, (p, bd) = self._estimate(73.0, wu_high=75.0)
        assert r["running_max"] == 73.0
        assert bd["lock_state"] is None
        assert p > 0.05, "the bucket the max sits in keeps a real chance"

    def test_a_routine_report_past_the_bucket_still_counts_but_stays_statistical(self):
        """The failure case: the settlement reading itself is past the top —
        the bucket is out, but as a statistical call, never a hard lock."""
        r, (p, bd) = self._estimate(75.0)
        assert r["running_max"] == 75.0
        assert bd["lock_state"] == "yes_impossible_unconfirmed"
        # The statistical path keeps a wide σ (≥2°F) from the Wunderground era,
        # so a bucket 1.5°F under the max still gets ~23% — conservative for a
        # NO buy, and a YES at that price is blocked by the buy floors.
        assert p < 0.5
