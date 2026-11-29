"""Does the price wait for the report, city by city? (R-2026-11-29i)

The Challenger's free check before looking for live sensor feeds abroad: if a
city's dead buckets lose most of their price in the 15 minutes BEFORE the report
that kills them, someone there already trades on something faster than the
report (a live national feed, SPECIs, or a good nowcast) and a new feed would
add little. If the price waits for the report — as in the US, where no live
sensor feed exists — a fast feed would be new information.

For every bucket a routine METAR killed (2–26 Nov, routine reports only, rules'
rounding), with a YES mid ≥ 5¢ 15 minutes before the observation: the YES mid at
O − 15, O − 5 and O − 1 min, and the share of the O − 15 price still left at
O − 1, per city with a 90% bootstrap interval. Conditioned on the bucket dying,
so read it across cities (the US is the "nobody can see the sensor" benchmark),
not as an absolute.

Needs `<DATA>/metar_rcpt/` (`32_`) and `<DATA>/ph/` (`04_`).

    python -I 35_pre_report_repricing_by_city.py <DATA>
"""
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from importlib import import_module
from zoneinfo import ZoneInfo

import numpy as np

S = sys.argv[1]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
m16 = import_module("16_speci_settlement_check")
CITY, temp_c, whole, parse_bucket = m16.CITY, m16.temp_c, m16.whole, m16.parse_bucket


def main():
    meta = json.load(open(os.path.join(S, "ph", "ph_meta.json")))
    z = np.load(os.path.join(S, "ph", "ph_series.npz"))
    mk = defaultdict(dict)
    for m in meta:
        if m["city"] in CITY:
            mk[(m["city"], m["day"])][m["bucket"]] = (parse_bucket(m["bucket"]), m["token"])

    def mid(tok, t):
        k = f"t_{tok}"
        if k not in z.files:
            return None
        tt, pp = z[k], z[f"p_{tok}"]
        i = np.searchsorted(tt, t, side="right") - 1
        return None if i < 0 else float(pp[i])

    res, gaps = defaultdict(list), defaultdict(list)
    for (city, day), bk in mk.items():
        icao, zone, unit = CITY[city]
        path = os.path.join(S, "metar_rcpt", f"{icao}.json")
        if not os.path.exists(path):
            continue
        tz, rows = ZoneInfo(zone), []
        for x in json.load(open(path)):
            raw = x.get("rawOb") or ""
            if raw.startswith("SPECI") or x.get("metarType") == "SPECI":
                continue
            if datetime.fromtimestamp(x["obsTime"], timezone.utc).astimezone(tz).date().isoformat() != day:
                continue
            c, _ = temp_c(raw)
            if c is not None:
                rows.append((x["obsTime"], whole(c, unit)))
        rows.sort()
        prev_v, prev_t = -999, None
        for ot, v in rows:
            if v > prev_v:
                for (lo, hi), tok in bk.values():
                    if hi < 10 ** 6 and prev_v <= hi < v and prev_t is not None:
                        p = [mid(tok, ot - s) for s in (900, 300, 60)]
                        if None not in p and p[0] >= 0.05:
                            res[city].append(p)
                            gaps[city].append((ot - prev_t) / 60)
                prev_v = v
            prev_t = ot
    rng = np.random.default_rng(1)

    def left(r):
        return r[:, 2].mean() / r[:, 0].mean()

    out = []
    for city, r in res.items():
        r = np.array(r)
        if len(r) < 10:
            continue
        boots = [left(r[rng.integers(0, len(r), len(r))]) for _ in range(2000)]
        out.append((left(r), city, len(r), r[:, 0].mean(), r[:, 1].mean(), r[:, 2].mean(),
                    *np.percentile(boots, [5, 95]), np.median(gaps[city])))
    print("Buckets killed by a routine report, YES ≥ 5¢ 15 min before: share of that price left 1 min before")
    for f, city, n, a, b, c, lo, hi, gap in sorted(out):
        print(f"  {city:14} n={n:3}  YES O−15 {a:.2f}  O−5 {b:.2f}  O−1 {c:.2f}  left {f:4.0%} [{lo:4.0%}, {hi:4.0%}]"
              f"  reports every {gap:.0f} min")
    us = np.array([p for city in res if CITY[city][2] == "F" for p in res[city]])
    print(f"\nUS pooled (no live sensor feed exists): n={len(us)}  left {left(us):.0%}")


if __name__ == "__main__":
    main()
