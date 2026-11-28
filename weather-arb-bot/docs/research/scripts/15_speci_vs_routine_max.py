"""Does counting SPECI reports change the settled daily high? (R-2026-11-28b)

Polymarket's November rules settle every city except Hong Kong on the highest
temperature in *routine* METARs only — SPECI reports "do not count" — read from
the T-group in tenths of °C (body temperature if no T-group), rounded half-up to
whole °F or °C. The bot's running max reads every report, SPECI included.

This script fetches the last N hours of METARs for the settlement stations and,
for each complete local day, compares the routine-only value with the value from
all reports. Run from the repository root:

    python -I weather-arb-bot/docs/research/scripts/15_speci_vs_routine_max.py [hours=96]
"""
import math
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

# station: (IANA zone, unit of the market's buckets)
STATIONS = {
    "EHAM": ("Europe/Amsterdam", "C"), "LTAC": ("Europe/Istanbul", "C"), "KATL": ("America/New_York", "F"),
    "KAUS": ("America/Chicago", "F"), "ZBAA": ("Asia/Shanghai", "C"), "SAEZ": ("America/Argentina/Buenos_Aires", "C"),
    "RKPK": ("Asia/Seoul", "C"), "FACT": ("Africa/Johannesburg", "C"), "ZUUU": ("Asia/Shanghai", "C"),
    "KORD": ("America/Chicago", "F"), "ZUCK": ("Asia/Shanghai", "C"), "KDAL": ("America/Chicago", "F"),
    "KDEN": ("America/Denver", "F"), "ZGGG": ("Asia/Shanghai", "C"), "EFHK": ("Europe/Helsinki", "C"),
    "KHOU": ("America/Chicago", "F"), "LTFM": ("Europe/Istanbul", "C"), "OEJN": ("Asia/Riyadh", "C"),
    "OPKC": ("Asia/Karachi", "C"), "WMKK": ("Asia/Kuala_Lumpur", "C"), "EGLC": ("Europe/London", "C"),
    "KLAX": ("America/Los_Angeles", "F"), "VILK": ("Asia/Kolkata", "C"), "LEMD": ("Europe/Madrid", "C"),
    "RPLL": ("Asia/Manila", "C"), "MMMX": ("America/Mexico_City", "C"), "KMIA": ("America/New_York", "F"),
    "LIMC": ("Europe/Rome", "C"), "UUWW": ("Europe/Moscow", "C"), "EDDM": ("Europe/Berlin", "C"),
    "KLGA": ("America/New_York", "F"), "MPMG": ("America/Panama", "C"), "LFPB": ("Europe/Paris", "C"),
    "ZSQD": ("Asia/Shanghai", "C"), "KSFO": ("America/Los_Angeles", "F"), "SBGR": ("America/Sao_Paulo", "C"),
    "KSEA": ("America/Los_Angeles", "F"), "RKSI": ("Asia/Seoul", "C"), "ZSPD": ("Asia/Shanghai", "C"),
    "ZGSZ": ("Asia/Shanghai", "C"), "WSSS": ("Asia/Singapore", "C"), "RCSS": ("Asia/Taipei", "C"),
    "LLBG": ("Asia/Jerusalem", "C"), "RJTT": ("Asia/Tokyo", "C"), "CYYZ": ("America/Toronto", "C"),
    "EPWA": ("Europe/Warsaw", "C"), "NZWN": ("Pacific/Auckland", "C"), "ZHHH": ("Asia/Shanghai", "C"),
}
T_GROUP = re.compile(r"\sT([01])(\d{3})([01])(\d{3})\b")
BODY = re.compile(r"\s(M?\d{2})/(M?\d{2})?\s")


def temp_c(raw: str):
    m = T_GROUP.search(raw)
    if m:
        return (-1 if m.group(1) == "1" else 1) * int(m.group(2)) / 10
    m = BODY.search(" " + raw.split(" RMK")[0] + " ")
    if m:
        v = m.group(1)
        return -int(v[1:]) if v.startswith("M") else int(v)
    return None


def settle(c: float, unit: str) -> int:
    v = c * 9 / 5 + 32 if unit == "F" else c
    return math.floor(v + 0.5 + 1e-9)


def main(hours: int = 96):
    ids = list(STATIONS)
    rows = []
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=60) as cl:
        # One station per request: the API silently stops at 400 records, and
        # four stations x 96 h exceeded that (the first version lost reports).
        for icao in ids:
            r = cl.get("https://aviationweather.gov/api/data/metar",
                       params={"ids": icao, "format": "json", "hours": hours})
            got = r.json() if r.status_code == 200 else []
            if len(got) >= 400:
                print(f"warning: {icao} hit the 400-record cap; shorten the window", flush=True)
            rows += got
    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=hours)
    days = defaultdict(lambda: {"routine": [], "all": [], "speci": 0})
    for r in rows:
        icao, raw = r.get("icaoId"), r.get("rawOb") or ""
        if icao not in STATIONS:
            continue
        c = temp_c(raw)
        if c is None:
            continue
        tz = ZoneInfo(STATIONS[icao][0])
        local = datetime.fromtimestamp(r["obsTime"], timezone.utc).astimezone(tz)
        key = (icao, local.date())
        is_speci = raw.startswith("SPECI") or r.get("metarType") == "SPECI"
        days[key]["all"].append(c)
        if is_speci:
            days[key]["speci"] += 1
        else:
            days[key]["routine"].append(c)
    n = differ = higher = with_speci = 0
    examples = []
    for (icao, d), v in sorted(days.items()):
        tz = ZoneInfo(STATIONS[icao][0])
        d0 = datetime(d.year, d.month, d.day, tzinfo=tz)
        if d0 < start or d0 + timedelta(days=1) > now or not v["routine"]:
            continue  # only complete local days inside the window
        n += 1
        unit = STATIONS[icao][1]
        a, b = settle(max(v["routine"]), unit), settle(max(v["all"]), unit)
        with_speci += v["speci"] > 0
        if a != b:
            differ += 1
            higher += b > a
            examples.append(f"{icao} {d}: routine {max(v['routine'])}°C -> {a}{unit}, "
                            f"with SPECI {max(v['all'])}°C -> {b}{unit} ({v['speci']} SPECI)")
    print(f"window {hours} h, {len(rows)} reports, {n} complete station-days, "
          f"{with_speci} with at least one SPECI")
    print(f"settled value differs when SPECI is counted: {differ} of {n} station-days "
          f"({100 * differ / max(n, 1):.1f}%), all-reports higher in {higher}")
    for e in examples:
        print("  " + e)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 96)
