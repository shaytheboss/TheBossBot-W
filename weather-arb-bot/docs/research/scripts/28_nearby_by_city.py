"""Which cities does the nearby-station signal help? (R-2026-11-29g)

Replays the bot's nearby rule (app/nearby/signal.py, unchanged) on November with
the settlement reading the rules use (routine METARs, whole °F/°C), every 10
minutes of each local day:

  fires   ≥2 neighbours with a fresh reading (≤80 min, ≥3 readings today) and
          ≥60% of them ≥1°F below their own high of the day;
  bucket  the one holding the settlement station's routine max so far, YES mid
          30–85¢;
  peak    past the city's usual peak: ≥50% of the PREVIOUS November days had
          their high by this local hour (no look-ahead);
  buy     YES at the mid 5 minutes later (a person reacting) − a 2¢ half-spread;
          first firing per city-day only; hold to settlement.

Pre-registered city split (fixed before results, physical, from Adama's
stations.json): a city's neighbours are REPRESENTATIVE when their median
|Δelevation| ≤ 60 m and median |Δdistance-to-sea| ≤ 20 km.

Needs <DATA>/metar_nov/, <DATA>/metar_nb/ (neighbour METARs), <DATA>/ph/.
Optional: a JSON {target ICAO: [neighbours to keep]} — Adama's outcome-free
peak-timing audit (R-2026-11-29h) — replays the rule with those neighbours only.

    python -I 28_nearby_by_city.py <DATA> [keep.json]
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

import numpy as np

S = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(HERE, "..", "..", "team", "mispar"))
from app.nearby.stations import NEARBY  # noqa: E402
from stats_toolkit import clustered_mean, wilson_ci  # noqa: E402

m16 = __import__("importlib").import_module("16_speci_settlement_check") if False else None
sys.path.insert(0, HERE)
from importlib import import_module  # noqa: E402

s16 = import_module("16_speci_settlement_check")
CITY, temp_c, whole, parse_bucket = s16.CITY, s16.temp_c, s16.whole, s16.parse_bucket
HALF = 0.02
DELAY = 300
KEEP = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else None


def f_of(c):
    return c * 9 / 5 + 32


def load(path):
    return json.load(open(path)) if os.path.exists(path) else []


def main():
    stations = json.load(open(os.path.join(REPO, "docs", "team", "adama", "stations.json")))
    repr_city = {}
    for name, v in stations.items():
        nb = v.get("neighbours") or []
        de = [abs(n["d_elev"]) for n in nb if n.get("d_elev") is not None]
        ds = [abs(n["d_sea_km"]) for n in nb if n.get("d_sea_km") is not None]
        if not nb:
            continue
        rep = (st.median(de) if de else 999) <= 60 and (st.median(ds) if ds else 0) <= 20
        repr_city[v["icao"]] = rep
    meta = json.load(open(os.path.join(S, "ph", "ph_meta.json")))
    z = np.load(os.path.join(S, "ph", "ph_series.npz"))
    markets = defaultdict(dict)
    for m in meta:
        if m["city"] in CITY:
            markets[(m["city"], m["day"])][m["bucket"]] = (parse_bucket(m["bucket"]), m["token"], m["yes_won"])

    def mid_at(tok, t):
        k = f"t_{tok}"
        if k not in z.files:
            return None
        tt, pp = z[k], z[f"p_{tok}"]
        i = np.searchsorted(tt, t, side="right") - 1
        return None if i < 0 or t - tt[i] > 3600 else float(pp[i])

    cache = {}

    def series(icao, routine_only):
        key = (icao, routine_only)
        if key not in cache:
            src = os.path.join(S, "metar_nov" if routine_only else "metar_nb", f"{icao}.json")
            rows = load(src)
            if not rows and not routine_only:
                rows = load(os.path.join(S, "metar_nov", f"{icao}.json"))
            out = []
            for x in rows:
                raw = x.get("rawOb") or ""
                if routine_only and (raw.startswith("SPECI") or x.get("metarType") == "SPECI"):
                    continue
                c, _ = temp_c(raw)
                if c is not None:
                    out.append((x["obsTime"], c))
            cache[key] = sorted(out)
        return cache[key]

    # each city's daily peak hour (routine max), for the past-peak share
    peak_hours = defaultdict(dict)
    for (city, day), bk in markets.items():
        icao, zone, unit = CITY[city]
        tz = ZoneInfo(zone)
        d0 = datetime.fromisoformat(day).replace(tzinfo=tz).timestamp()
        rows = [(t, c) for t, c in series(icao, True) if d0 <= t < d0 + 86400]
        if len(rows) >= 12:
            mx = max(c for _, c in rows)
            t_first = min(t for t, c in rows if c == mx)
            peak_hours[city][day] = datetime.fromtimestamp(t_first, tz).hour + datetime.fromtimestamp(t_first, tz).minute / 60

    trades = []
    for (city, day), bk in sorted(markets.items()):
        icao, zone, unit = CITY[city]
        nbs = [n for n, _, _ in NEARBY.get(icao, ())]
        if KEEP is not None:
            nbs = [n for n in nbs if n in KEEP.get(icao, [])]
        if not nbs or len([1 for _, _, w in bk.values() if w]) != 1:
            continue
        tz = ZoneInfo(zone)
        d0 = datetime.fromisoformat(day).replace(tzinfo=tz).timestamp()
        own = [(t, c) for t, c in series(icao, True) if d0 <= t < d0 + 86400]
        if len(own) < 12:
            continue
        prev_peaks = [h for dd, h in peak_hours[city].items() if dd < day]
        nbr = {n: [(t, c) for t, c in series(n, False) if d0 <= t < d0 + 86400] for n in nbs}
        for step in range(10 * 6, 21 * 6):                       # 10:00–21:00 local, every 10 min
            t = d0 + step * 600
            hour = step / 6
            if len(prev_peaks) < 5 or sum(1 for h in prev_peaks if h <= hour) / len(prev_peaks) < 0.5:
                continue
            known = [(ot, c) for ot, c in own if ot + 300 <= t]
            if not known:
                continue
            v = whole(max(c for _, c in known), unit)
            live, falling = 0, 0
            for n, rows in nbr.items():
                rs = [(ot, c) for ot, c in rows if ot + 300 <= t]
                if len(rs) < 3 or t - rs[-1][0] > 80 * 60:
                    continue
                live += 1
                if f_of(max(c for _, c in rs)) - f_of(rs[-1][1]) >= 1.0:
                    falling += 1
            if live < 2 or falling / live < 0.6:
                continue
            hold = next((b for b, ((lo, hi), _, _) in bk.items() if lo <= v <= hi), None)
            if hold is None:
                continue
            tok, won = bk[hold][1], bk[hold][2]
            mid0 = mid_at(tok, t)
            if mid0 is None or not (0.30 <= mid0 <= 0.85):
                continue
            mid5 = mid_at(tok, t + DELAY)
            if mid5 is None:
                continue
            trades.append(dict(city=city, day=day, bucket=hold, won=1.0 if won else 0.0, mid0=mid0, mid5=mid5,
                               hour=hour, rep=repr_city.get(icao), half="2-13" if day <= "2026-11-13" else "14-26",
                               pnl0=(1.0 if won else 0.0) - mid0 - HALF, pnl5=(1.0 if won else 0.0) - mid5 - HALF))
            break                                                  # first firing per city-day
    print(f"{len(trades)} signals on {len({(t['city'], t['day']) for t in trades})} city-days, "
          f"{len({t['city'] for t in trades})} cities")

    def summ(label, ev, key="pnl5"):
        if not ev:
            return
        k = int(sum(e["won"] for e in ev))
        lo, hi = wilson_ci(k, len(ev))
        r = clustered_mean([e[key] for e in ev], [e["day"] for e in ev])
        print(f"  {label:34} n {len(ev):3}  won {k}/{len(ev)} ({100 * k / len(ev):.0f}%, CI {100 * lo:.0f}-{100 * hi:.0f}) "
              f"mid {st.mean(e['mid5'] for e in ev):.2f}  {100 * r['mean']:+.1f}¢/share (t {r['t']:.2f})")
    print("all, bought 5 min after the signal, 2¢ half-spread:")
    summ("all", trades)
    summ("  at the signal minute (no delay)", trades, "pnl0")
    for h in ("2-13", "14-26"):
        summ(f"  half {h}", [e for e in trades if e["half"] == h])
    print("pre-registered split (representative neighbours):")
    summ("representative", [e for e in trades if e["rep"]])
    summ("not representative", [e for e in trades if e["rep"] is False])
    for h in ("2-13", "14-26"):
        summ(f"  representative, half {h}", [e for e in trades if e["rep"] and e["half"] == h])
        summ(f"  not repr., half {h}", [e for e in trades if e["rep"] is False and e["half"] == h])
    print("by city (small samples — descriptive only):")
    by = defaultdict(list)
    for e in trades:
        by[e["city"]].append(e)
    rows = []
    for c, ev in by.items():
        h1 = [e["pnl5"] for e in ev if e["half"] == "2-13"]
        h2 = [e["pnl5"] for e in ev if e["half"] == "14-26"]
        rows.append((st.mean(e["pnl5"] for e in ev), c, len(ev), int(sum(e["won"] for e in ev)),
                     st.mean(h1) if h1 else None, st.mean(h2) if h2 else None, ev[0]["rep"]))
    for mean, c, n, k, h1, h2, rep in sorted(rows, reverse=True):
        f = lambda x: "  —  " if x is None else f"{100 * x:+5.1f}"
        print(f"  {c:14} n {n:2} won {k:2}  {100 * mean:+6.1f}¢   halves {f(h1)} / {f(h2)}   repr={rep}")
    both = [(r[4], r[5]) for r in rows if r[4] is not None and r[5] is not None]
    if len(both) >= 5:
        a = [x for x, _ in both]
        b = [y for _, y in both]
        ra = {v: i for i, v in enumerate(sorted(a))}
        rb = {v: i for i, v in enumerate(sorted(b))}
        da = [ra[x] for x in a]
        db = [rb[y] for y in b]
        n = len(da)
        rho = 1 - 6 * sum((x - y) ** 2 for x, y in zip(da, db)) / (n * (n * n - 1))
        print(f"city persistence: rank correlation of half 1 vs half 2 per city = {rho:+.2f} (n {n} cities)")
    json.dump(trades, open(os.path.join(S, "nearby_by_city" + ("_keep" if KEEP else "") + ".json"), "w"))


if __name__ == "__main__":
    main()
