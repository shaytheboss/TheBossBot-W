"""Locks from the settlement reading itself (R-2026-11-29a).

The rules settle on the highest routine METAR of the local day (T-group tenths,
rounded half up), and that reading reproduced 1142/1142 November buckets
(R-2026-11-28d). It only rises during the day, so once it has passed a bucket's
top, that bucket cannot win ("dead"); once it has reached the floor of the
open-ended top bucket, that bucket has won ("locked").

For every closed November market (Hong Kong excluded) this script replays the
routine reports in time order and records each bucket's death, then asks:
  1. Did any dead bucket ever win (should be 0)?
  2. What was the dead bucket's YES price when the report became public and
     after — i.e. how much a NO buyer could still collect?
Reports are assumed public `PUBLISH_LAG` minutes after their observation time
(METARs are observed at ~:50-:55 and appear within minutes; checked below on
aviationweather's receipt time when available).

Needs <DATA>/metar_nov/ (script 16) and <DATA>/ph/ (script 04).

    python -I 22_routine_metar_locks.py <DATA>
"""
import json
import math
import os
import re
import statistics as st
import sys
from collections import defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np

S = sys.argv[1]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from importlib import import_module  # noqa: E402

m16 = import_module("16_speci_settlement_check")  # reuses CITY, temp_c, whole, parse_bucket
CITY, temp_c, whole, parse_bucket = m16.CITY, m16.temp_c, m16.whole, m16.parse_bucket
PUBLISH_LAG = 5  # minutes after the observation time
LAGS = (0, 5, 15, 60)  # minutes after publication


def main():
    meta = json.load(open(os.path.join(S, "ph", "ph_meta.json")))
    z = np.load(os.path.join(S, "ph", "ph_series.npz"))
    markets = defaultdict(dict)
    for m in meta:
        if m["city"] in CITY:
            markets[(m["city"], m["day"])][m["bucket"]] = (parse_bucket(m["bucket"]), m["token"], m["yes_won"])

    def price(tok, t):
        k = f"t_{tok}"
        if k not in z.files:
            return None
        tt, pp = z[k], z[f"p_{tok}"]
        i = np.searchsorted(tt, t, side="right") - 1
        return None if i < 0 else float(pp[i])

    reports = {}
    events, dead_won, locked_lost = [], 0, 0
    receipt_lags = []
    for (city, day), bk in sorted(markets.items()):
        icao, zone, unit = CITY[city]
        tz = ZoneInfo(zone)
        if icao not in reports:
            reports[icao] = json.load(open(os.path.join(S, "metar_nov", f"{icao}.json")))
        rows = []
        for r in reports[icao]:
            raw = r.get("rawOb") or ""
            if raw.startswith("SPECI") or r.get("metarType") == "SPECI":
                continue
            if datetime.fromtimestamp(r["obsTime"], timezone.utc).astimezone(tz).date().isoformat() != day:
                continue
            c, _ = temp_c(raw)
            if c is not None:
                rows.append((r["obsTime"], c))
        rows.sort()
        top = max(bk, key=lambda b: bk[b][0][0])
        dead, locked, v = set(), False, None
        for ts, c in rows:
            nv = whole(c, unit)
            if v is not None and nv <= v:
                continue
            v = nv
            local_h = datetime.fromtimestamp(ts, timezone.utc).astimezone(tz).hour
            t_pub = ts + 60 * PUBLISH_LAG
            for b, ((lo, hi), tok, won) in bk.items():
                kind = None
                if b not in dead and hi < v:
                    dead.add(b)
                    kind = "dead"
                    dead_won += won
                elif b == top and not locked and v >= lo:
                    locked = True
                    kind = "locked"
                    locked_lost += not won
                if kind:
                    p = {lag: price(tok, t_pub + 60 * lag) for lag in LAGS}
                    p_before = price(tok, ts - 600)
                    if p[0] is not None and p_before is not None:
                        events.append(dict(city=city, day=day, kind=kind, bucket=b, won=won, hour=local_h,
                                           before=p_before, **{f"p{lag}": p[lag] for lag in LAGS}))
    for kind in ("dead", "locked"):
        ev = [e for e in events if e["kind"] == kind]
        print(f"\n{kind} buckets: {len(ev)} events with prices on {len({(e['city'], e['day']) for e in ev})} city-days")
        if kind == "dead":
            print(f"  dead bucket later won: {dead_won} (all dead events, priced or not)")
            # value left for a NO buyer = YES price (the bucket pays 0)
            for lag in LAGS:
                vals = [e[f"p{lag}"] for e in ev if e[f"p{lag}"] is not None]
                print(f"  +{lag:>2} min after publication: YES mid mean {100 * st.mean(vals):.2f}c, "
                      f">=2c in {sum(x >= .02 for x in vals)}, >=5c in {sum(x >= .05 for x in vals)}, "
                      f">=10c in {sum(x >= .10 for x in vals)} of {len(vals)}")
            print(f"  10 min before the report: YES mid mean {100 * st.mean(e['before'] for e in ev):.2f}c")
            big = [e for e in ev if e["p5"] is not None and e["p5"] >= .05]
            print(f"  events still >=5c five minutes after publication: {len(big)}; by local hour "
                  f"{sorted(defaultdict(int, {h: sum(1 for e in big if e['hour'] == h) for h in range(24)}).items())[:0]}")
            hours = defaultdict(int)
            for e in big:
                hours[e["hour"]] += 1
            print("   ", dict(sorted(hours.items())))
            for e in sorted(big, key=lambda e: -e["p5"])[:12]:
                print(f"    {e['city']} {e['day']} {e['bucket']}: before {e['before']:.3f}, "
                      f"+0 {e['p0']:.3f}, +5 {e['p5']:.3f}, +15 {e['p15']:.3f}, +60 {e['p60']}")
        else:
            print(f"  locked bucket later lost: {locked_lost}")
            for lag in LAGS:
                vals = [e[f"p{lag}"] for e in ev if e[f"p{lag}"] is not None]
                print(f"  +{lag:>2} min: YES mid mean {100 * st.mean(vals):.2f}c, <=95c in "
                      f"{sum(x <= .95 for x in vals)}, <=90c in {sum(x <= .90 for x in vals)} of {len(vals)}")
    json.dump(events, open(os.path.join(S, "locks_events.json"), "w"))


if __name__ == "__main__":
    main()
