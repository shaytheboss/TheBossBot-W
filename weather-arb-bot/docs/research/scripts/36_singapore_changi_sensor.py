"""Singapore: does NEA's live one-minute Changi reading lead the market? (R-2026-11-29j)

`35_` found Singapore among the cities where a dead bucket's price waits for the
report, and Singapore publishes official one-minute air temperatures free and
live (data.gov.sg; on 29.11 a reading appeared ~3 min after its time). Station
S24 "Changi Meteorological Station" is ~1 km from WSSS. The Challenger's
conditions, in order:

  1. match — the S24 reading at each routine METAR's minute, rounded to whole
     °C, must equal the METAR's temperature ≥ 95% of the time (it is not
     necessarily the same instrument);
  2. the script-34 test — first minute the reading would round above a live
     bucket's top by a margin (pre-stated: 0 and 0.5 °C), reports still allowing
     it, YES ≥ 2¢ → buy NO at the mid 1 / 5 / 10 min later; outcome = the bucket
     dead by the day's routine max;
  3. a live latency log (not here).

Fetches `<DATA>/sg/<date>.json` (S24 only; ~58 requests a day) and needs
`<DATA>/metar_rcpt/WSSS.json` (`32_`) and `<DATA>/ph/` (`04_`).

    python -I 36_singapore_changi_sensor.py <DATA>
"""
import json
import math
import os
import re
import statistics as st
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import numpy as np

S = sys.argv[1]
STATION = "S24"
TZ = ZoneInfo("Asia/Singapore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from importlib import import_module  # noqa: E402

m16 = import_module("16_speci_settlement_check")
parse_bucket = m16.parse_bucket
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "team", "mispar"))
import stats_toolkit as tk  # noqa: E402

BODY = re.compile(r"\s(M?\d{2})/(M?\d{2})?(?=\s)")


def fetch_day(cl, d):
    path = os.path.join(S, "sg", f"{d.isoformat()}.json")
    if os.path.exists(path):
        return json.load(open(path))
    out, token = {}, None
    for _ in range(80):
        params = {"date": d.isoformat()}
        if token:
            params["paginationToken"] = token
        for attempt in range(5):
            r = cl.get("https://api-open.data.gov.sg/v2/real-time/api/air-temperature", params=params)
            if r.status_code == 200:
                break
            time.sleep(2 + 3 * attempt)
        data = r.json()["data"]
        for rd in data["readings"]:
            for x in rd["data"]:
                if x["stationId"] == STATION:
                    out[int(datetime.fromisoformat(rd["timestamp"]).timestamp())] = x["value"]
        token = data.get("paginationToken")
        if not token:
            break
        time.sleep(0.15)
    json.dump(out, open(path, "w"))
    return {str(k): v for k, v in out.items()}


def main():
    os.makedirs(os.path.join(S, "sg"), exist_ok=True)
    sensor = {}
    with httpx.Client(timeout=60, headers={"User-Agent": "Mozilla/5.0"}) as cl:
        d = date(2026, 11, 1)
        while d <= date(2026, 11, 27):
            sensor.update({int(k): float(v) for k, v in fetch_day(cl, d).items()})
            d += timedelta(days=1)
    print(f"{STATION}: {len(sensor)} one-minute readings, {min(sensor)}..{max(sensor)}")

    reps = []
    for x in json.load(open(os.path.join(S, "metar_rcpt", "WSSS.json"))):
        raw = x.get("rawOb") or ""
        if raw.startswith("SPECI") or x.get("metarType") == "SPECI":
            continue
        m = BODY.search(" " + raw.split(" RMK")[0] + " ")
        if m:
            v = m.group(1)
            reps.append((x["obsTime"], -int(v[1:]) if v.startswith("M") else int(v)))
    reps.sort()
    print("\n1. Match: S24 reading rounded half up vs the routine METAR's whole °C")
    for lag in (-5, -2, -1, 0, 1):
        pairs = [(sensor[t - t % 60 + 60 * lag], c) for t, c in reps if t - t % 60 + 60 * lag in sensor]
        ok = sum(math.floor(s + 0.5) == c for s, c in pairs)
        diff = st.mean(s - c for s, c in pairs) if pairs else float("nan")
        print(f"  reading at METAR minute {lag:+d}: {ok}/{len(pairs)} = {ok / max(len(pairs), 1):.1%}  "
              f"(mean reading − METAR {diff:+.2f} °C)")

    meta = json.load(open(os.path.join(S, "ph", "ph_meta.json")))
    z = np.load(os.path.join(S, "ph", "ph_series.npz"))

    def mid(tok, t):
        k = f"t_{tok}"
        if k not in z.files:
            return None
        tt, pp = z[k], z[f"p_{tok}"]
        i = np.searchsorted(tt, t, side="right") - 1
        return None if i < 0 else float(pp[i])

    markets = defaultdict(dict)
    for m in meta:
        if m["city"] == "singapore":
            markets[m["day"]][m["bucket"]] = (parse_bucket(m["bucket"]), m["token"])
    cross = []
    for day, bk in sorted(markets.items()):
        t0 = datetime.fromisoformat(day).replace(tzinfo=TZ).timestamp()
        rows = [(t, c) for t, c in reps if t0 <= t < t0 + 86400]
        if not rows:
            continue
        day_max = max(c for _, c in rows)
        for (lo, hi), tok in bk.values():
            if hi >= 10 ** 6:
                continue
            for margin in (0.0, 0.5):
                for t in range(int(t0) + 6 * 3600, int(t0) + 86400, 60):
                    if sensor.get(t, -99) >= hi + 0.5 + margin:
                        rm = max((c for ot, c in rows if ot <= t), default=-99)
                        p1 = mid(tok, t + 60)
                        if rm <= hi and p1 is not None and p1 >= 0.02:
                            cross.append(dict(margin=margin, dead=day_max > hi, day=day, t=t,
                                              p1=p1, p5=mid(tok, t + 300), p10=mid(tok, t + 600),
                                              pm1=mid(tok, t - 60)))
                        break
    print("\n2. First reading that would round above a live bucket's top (+ margin), YES ≥ 2¢, 06:00–24:00:")
    for margin in (0.0, 0.5):
        u = [e for e in cross if e["margin"] == margin]
        if not u:
            print(f"  margin {margin} °C: no crossings")
            continue
        print(f"  margin {margin} °C: {len(u)} crossings on {len({e['day'] for e in u})} days, "
              f"dead {np.mean([e['dead'] for e in u]):.1%}")
        for key, name in (("p1", "+1 min"), ("p5", "+5 min"), ("p10", "+10 min")):
            vals = [e["dead"] - (1 - e[key]) for e in u if e[key] is not None]
            r = tk.clustered_mean(vals, [e["day"] for e in u if e[key] is not None])
            print(f"    NO at the mid {name:7}: {100 * r['mean']:+.1f}¢/share (t {r['t']:.2f}, n {len(vals)})")
        half = [[e["dead"] - (1 - e["p1"]) for e in u if (e["day"] <= "2026-11-13") == h] for h in (True, False)]
        print(f"    halves 2–13 / 14–26 Nov: {100 * np.mean(half[0]) if half[0] else float('nan'):+.1f} / "
              f"{100 * np.mean(half[1]) if half[1] else float('nan'):+.1f}¢; YES mid t−1 → t+1: "
              f"{100 * np.mean([e['p1'] - e['pm1'] for e in u if e['pm1'] is not None]):+.2f}¢")


if __name__ == "__main__":
    main()
