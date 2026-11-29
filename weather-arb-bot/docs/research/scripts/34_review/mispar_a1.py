"""Mispar robustness checks on sensor_crossings.json. Run: botvenv/bin/python mispar_tmp/a1.py (cwd=scratchpad)"""
import json, sys, statistics as st, numpy as np
from collections import defaultdict, Counter
sys.path.insert(0, "/home/user/TheBossBot-W/weather-arb-bot/docs/team/mispar")
import stats_toolkit as tk
u = json.load(open("sensor_crossings.json"))
meta = json.load(open("ph/ph_meta.json"))
z = np.load("ph/ph_series.npz")
won = {(m["city"], m["day"], m["bucket"]): m["yes_won"] for m in meta}
tok = {(m["city"], m["day"], m["bucket"]): m["token"] for m in meta}
def mid_at(e, t):
    k = f"t_{tok[(e['city'], e['day'], e['bucket'])]}"
    tt, pp = z[k], z["p_" + k[2:]]
    i = np.searchsorted(tt, t, side="right") - 1
    return (None, None) if i < 0 else (float(pp[i]), float(tt[i]))
def cm(vals, cl):
    r = tk.clustered_mean(vals, cl); return r
for mg in (0, 1):
    um = [e for e in u if e["margin"] == mg]
    print(f"=== margin {mg}: n={len(um)}")
    yw = [won[(e['city'], e['day'], e['bucket'])] for e in um]
    print("  dead vs settled-NO disagreements:", sum(1 for e, w in zip(um, yw) if e['dead'] == w),
          "| dead & yes_won:", sum(1 for e, w in zip(um, yw) if e['dead'] and w),
          "| not dead & not yes_won (lost below lo):", sum(1 for e, w in zip(um, yw) if not e['dead'] and not w))
    pnl = [(0 if w else 1) - (1 - e["p1"]) for e, w in zip(um, yw)]
    for name, key in (("city-day", lambda e: e["city"] + e["day"]), ("date", lambda e: e["day"]), ("city", lambda e: e["city"])):
        cl = [key(e) for e in um]; r = cm(pnl, cl)
        lo, hi = tk.cluster_bootstrap_ci(pnl, cl, b=4000)
        print(f"  settled P&L @+1 mid, cluster={name:8} G={len(set(cl)):3} mean {100*r['mean']:+.2f}¢ t {r['t']:.2f}  boot95 [{100*lo:+.1f}, {100*hi:+.1f}]¢")
    # staleness of p1
    gaps = []; pre = []
    for e in um:
        p, tt = mid_at(e, e["t"] + 60); gaps.append(e["t"] + 60 - tt)
        pm, _ = mid_at(e, e["t"] - 60); p10m, _ = mid_at(e, e["t"] - 600)
        pre.append((pm, p10m, e["p1"]))
    print("  age of the +1 min mid (s): pctl 50/90/99/max", np.percentile(gaps, [50, 90, 99, 100]).round(0))
    d1 = [c - a for a, b, c in pre if a is not None]; d10 = [c - b for a, b, c in pre if b is not None]
    print(f"  YES mid change t-1 -> t+1: mean {100*np.mean(d1):+.2f}¢ median {100*np.median(d1):+.2f}¢; t-10 -> t+1: mean {100*np.mean(d10):+.2f}¢")
    # one per city-day: earliest crossing
    first = {}
    for e, p in zip(um, pnl):
        k = (e["city"], e["day"])
        if k not in first or e["t"] < first[k][0]["t"]: first[k] = (e, p)
    v = [p for _, p in first.values()]; r = tk.clustered_mean(v, list(range(len(v))))
    print(f"  earliest crossing per city-day only: n={len(v)} mean {100*r['mean']:+.2f}¢ t {r['t']:.2f}")
    # per city-day mean as unit
    by = defaultdict(list)
    for e, p in zip(um, pnl): by[(e["city"], e["day"])].append(p)
    cnt = Counter(len(x) for x in by.values()); print("  crossings per city-day:", dict(sorted(cnt.items())))
    # p5 / p10 with settlement, and per-date-cluster
    for px in ("p5", "p10"):
        s = [(e, w) for e, w in zip(um, yw) if e[px] is not None]
        vals = [(0 if w else 1) - (1 - e[px]) for e, w in s]; cl = [e["day"] for e, _ in s]
        r = cm(vals, cl); print(f"  @{px} settled, date-clustered: {100*r['mean']:+.2f}¢ t {r['t']:.2f}")
    # weekly
    wk = defaultdict(list)
    for e, p in zip(um, pnl): wk[(int(e["day"][-2:]) - 2) // 6].append(p)
    print("  by ~6-day block:", {k: (round(100*st.mean(x), 1), len(x)) for k, x in sorted(wk.items())})
    # hour of day
    print("  calibration of price vs outcome (NO price bands):")
    for a, b in ((0, .5), (.5, .7), (.7, .9), (.9, .99)):
        s = [(e, w) for e, w in zip(um, yw) if a <= 1 - e["p1"] < b]
        if s:
            k = sum(1 for _, w in s if not w); lo, hi = tk.wilson_ci(k, len(s))
            print(f"    NO {a:.2f}-{b:.2f}: n={len(s):3} NO price {np.mean([1-e['p1'] for e,_ in s]):.3f} won {k/len(s):.3f} [{lo:.3f},{hi:.3f}]")
