"""How wrong is the bot when it reads the seeded station instead of the rules' one?
(R-2026-11-28e)

`app/utils/seed.py` runs at every start-up and resets four cities to stations the
rules do not use: New York KNYC (rules KLGA), Houston KIAH (KHOU), Dallas KDFW
(KDAL), London EGLL (EGLC). For every November event of those cities, compare the
settled bucket with the bucket from the seeded station's daily max (all reports,
as the bot reads it) and from the rules' station (routine reports only).

Needs <DATA>/ph/ph_meta.json and <DATA>/metar_nov/ (script 16). Fetches the four
seeded stations into <DATA>/metar_wrong/.

    python -I 21_wrong_station_check.py <DATA>
"""
import json
import math
import os
import re
import statistics as st
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

S = sys.argv[1]
WRONG = {"nyc": ("KNYC", "KLGA", "America/New_York", "F"), "houston": ("KIAH", "KHOU", "America/Chicago", "F"),
         "dallas": ("KDFW", "KDAL", "America/Chicago", "F"), "london": ("EGLL", "EGLC", "Europe/London", "C")}
T = re.compile(r"\sT([01])(\d{3})")
B = re.compile(r"\s(M?\d{2})/(M?\d{2})?(?=\s)")


def temp_c(raw):
    m = T.search(raw)
    if m:
        return (-1 if m.group(1) == "1" else 1) * int(m.group(2)) / 10
    m = B.search(" " + raw.split(" RMK")[0] + " ")
    if m:
        v = m.group(1)
        return -int(v[1:]) if v.startswith("M") else int(v)
    return None


def whole(c, unit):
    v = c * 9 / 5 + 32 if unit == "F" else c
    return math.floor(v + 0.5 + 1e-9)


def parse(lab):
    r = re.match(r"\s*(-?\d+)\s*-\s*(-?\d+)", lab)
    if r:
        return int(r.group(1)), int(r.group(2))
    n = [int(x) for x in re.findall(r"-?\d+", lab)]
    if "higher" in lab or "above" in lab:
        return n[0], 10 ** 6
    if "below" in lab or "lower" in lab:
        return -10 ** 6, n[0]
    return n[0], n[0]


def fetch():
    os.makedirs(os.path.join(S, "metar_wrong"), exist_ok=True)
    start = datetime(2026, 11, 1, tzinfo=timezone.utc)
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=60) as cl:
        for wrong, *_ in WRONG.values():
            path = os.path.join(S, "metar_wrong", f"{wrong}.json")
            if os.path.exists(path):
                continue
            recs = {}
            for k in range(0, 28, 4):
                end = start + timedelta(days=k + 4)
                r = cl.get("https://aviationweather.gov/api/data/metar",
                           params={"ids": wrong, "format": "json", "date": end.strftime("%Y-%m-%dT%H:%M:%SZ"), "hours": 96})
                rows = r.json() if r.status_code == 200 else []
                if len(rows) >= 400:
                    print("warning: 400-record cap hit for", wrong)
                for x in rows:
                    recs[(x["obsTime"], x["rawOb"])] = x
            json.dump(list(recs.values()), open(path, "w"))


def main():
    fetch()
    markets = defaultdict(dict)
    for m in json.load(open(os.path.join(S, "ph", "ph_meta.json"))):
        if m["city"] in WRONG:
            markets[(m["city"], m["day"])][m["bucket"]] = (parse(m["bucket"]), m["yes_won"])
    for city, (wrong, right, zone, unit) in WRONG.items():
        tz = ZoneInfo(zone)
        rows_w = json.load(open(os.path.join(S, "metar_wrong", f"{wrong}.json")))
        rows_r = json.load(open(os.path.join(S, "metar_nov", f"{right}.json")))

        def day_max(rows, day, routine_only):
            vals = [temp_c(x["rawOb"]) for x in rows
                    if datetime.fromtimestamp(x["obsTime"], timezone.utc).astimezone(tz).date().isoformat() == day
                    and not (routine_only and x["rawOb"].startswith("SPECI"))]
            vals = [v for v in vals if v is not None]
            return max(vals) if len(vals) >= 12 else None
        n = ok_w = ok_r = 0
        diffs = []
        for (c, day), bk in sorted(markets.items()):
            if c != city:
                continue
            winner = [b for b, (_, won) in bk.items() if won][0]

            def bucket(v, bk=bk):
                return next((b for b, ((lo, hi), _) in bk.items() if lo <= v <= hi), None)
            mw, mr = day_max(rows_w, day, False), day_max(rows_r, day, True)
            if mw is None or mr is None:
                continue
            n += 1
            ok_w += bucket(whole(mw, unit)) == winner
            ok_r += bucket(whole(mr, unit)) == winner
            diffs.append(whole(mw, unit) - whole(mr, unit))
        print(f"{city:8} seeded {wrong} vs rules {right}: {n} days; seeded station's bucket = settled "
              f"{ok_w}/{n} ({100 * ok_w / n:.0f}%); rules station {ok_r}/{n}; daily high {wrong}-{right}: "
              f"mean {st.mean(diffs):+.2f}, range {min(diffs)}..{max(diffs)} {unit}")


if __name__ == "__main__":
    main()
