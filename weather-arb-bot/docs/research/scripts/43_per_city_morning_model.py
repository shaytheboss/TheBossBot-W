"""Per-city test of the owner's morning-model idea, June–November (R-2026-12-01b, pre-registered).

The rule, cells, split and pass bars are fixed in RESEARCH.md R-2026-12-01b and
are not changed here:
  * 12:00 local, method P3 from `39_` (each model's max + rolling bias + k·anomaly
    over the last 3 h; the run available at 11:00), N(μ, σ) truncated at the
    running max; σ from previous days' residuals (pooled, as in `39_`);
  * a pick: |P3 probability − YES mid at 12:01| ≥ 10 points (YES above, NO below),
    one per bucket per day; scored at the mid (won − mid for YES, mid − won for
    NO), and at mid + 2¢;
  * cells: city × season (summer Jun–Aug, autumn Sep–Nov); discovery = days 1–15
    of each month, confirmation = days 16–end;
  * bar 1 — the pre-registered group A, pooled per season: ≥ +2¢ and clustered
    t ≥ 2 in both halves; bar 2 — a cell: discovery ≥ +3¢ and t ≥ 2, then
    confirmation ≥ +3¢ and t ≥ 2 (only discovery passers are shown in
    confirmation).

    python -I 43_per_city_morning_model.py prepare <ALL> <SIX> <NOV>   # merge June–Oct (42_) with November
    python -I 43_per_city_morning_model.py analyse <ALL>

`prepare` writes `<ALL>/metar_rcpt/` (IEM June–Oct + aviationweather November),
`<ALL>/ph/` (both price sets) and links `<ALL>/om_asof` to `<NOV>/om_asof`.
"""
import json
import math
import os
import sys
from collections import defaultdict
from datetime import date, timedelta
from importlib import import_module

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "team", "mispar"))
import stats_toolkit as tk  # noqa: E402

T, EDGE = 12, 0.10
FIRST, LAST = date(2026, 6, 1), date(2026, 11, 27)
SUMMER_A = {"ankara", "austin", "chongqing", "dallas", "helsinki", "london", "madrid", "moscow", "paris", "seattle",
            "warsaw"}
AUTUMN_A = {"amsterdam", "ankara", "atlanta", "beijing", "chengdu", "chicago", "guangzhou", "helsinki", "london",
            "lucknow", "madrid", "mexico-city", "moscow", "paris", "qingdao", "seattle", "taipei", "toronto", "warsaw",
            "wuhan"}


def season(d):
    return "summer" if d.month in (6, 7, 8) else "autumn"


def half(d):
    return "discovery" if d.day <= 15 else "confirmation"


def prepare(all_dir, six, nov):
    os.makedirs(os.path.join(all_dir, "metar_rcpt"), exist_ok=True)
    os.makedirs(os.path.join(all_dir, "ph"), exist_ok=True)
    for f in sorted(os.listdir(os.path.join(six, "metar_rcpt"))):
        recs = {x["obsTime"]: x for x in json.load(open(os.path.join(six, "metar_rcpt", f)))}
        nov_path = os.path.join(nov, "metar_rcpt", f)
        if os.path.exists(nov_path):
            for x in json.load(open(nov_path)):
                if date.fromtimestamp(x["obsTime"]) >= date(2026, 11, 1):
                    recs[x["obsTime"]] = x
        json.dump(sorted(recs.values(), key=lambda x: x["obsTime"]), open(os.path.join(all_dir, "metar_rcpt", f), "w"))
    meta, arrays = [], {}
    for src in (six, nov):
        meta += json.load(open(os.path.join(src, "ph", "ph_meta.json")))
        z = np.load(os.path.join(src, "ph", "ph_series.npz"))
        arrays.update({k: z[k] for k in z.files})
    np.savez_compressed(os.path.join(all_dir, "ph", "ph_series.npz"), **arrays)
    json.dump(meta, open(os.path.join(all_dir, "ph", "ph_meta.json"), "w"))
    link = os.path.join(all_dir, "om_asof")
    if not os.path.exists(link):
        os.symlink(os.path.abspath(os.path.join(nov, "om_asof")), link)
    print(f"prepared: {len(os.listdir(os.path.join(all_dir, 'metar_rcpt')))} stations, {len(meta)} buckets")


def bucket_p(mu, sd, lo, hi, unit, rm):
    f = (lambda v: (v - 32) * 5 / 9) if unit == "F" else (lambda v: v)
    cdf = lambda v: 0.5 * (1 + math.erf((f(v) - mu) / (sd * math.sqrt(2))))  # noqa: E731
    floor = rm - 0.5 if rm > -999 else -1e9
    lo_e, hi_e = max(lo - 0.5, floor), hi + 0.5
    if hi_e <= lo_e:
        return 0.0
    return max(0.0, cdf(hi_e) - cdf(lo_e)) / max(1e-9, 1 - cdf(floor))


def picks(all_dir):
    sys.argv = ["39_", all_dir, str(T)]
    m39 = import_module("39_morning_model_error")
    m39.DAYS = [FIRST + timedelta(days=i) for i in range((LAST - FIRST).days + 1)]
    meta = json.load(open(os.path.join(all_dir, "ph", "ph_meta.json")))
    z = np.load(os.path.join(all_dir, "ph", "ph_series.npz"))
    buckets = defaultdict(dict)
    for x in meta:
        buckets[(x["city"], x["day"])][x["bucket"]] = (m39.parse_bucket(x["bucket"]), x["token"], x["yes_won"])

    def mid(tok, t):
        k = f"t_{tok}"
        if k not in z.files:
            return None
        tt, pp = z[k], z[f"p_{tok}"]
        i = np.searchsorted(tt, t, side="right") - 1
        return None if i < 0 or t - tt[i] > 3600 else float(pp[i])

    ev = m39.add_predictors(m39.build_rows())
    resid, out = [], []
    for r in sorted(ev, key=lambda r: r["day"]):
        prev = [x[1] for x in resid if x[0] < r["day"]]
        sd = max(0.5, float(np.std(prev))) if len(prev) >= 60 else None
        resid.append((r["day"], r["actual_c"] - r["pred"]["P3"]))
        if sd is None:
            continue
        for (lo, hi), tok, won in buckets.get(r["key"], {}).values():
            mp = mid(tok, r["tT"] + 60)
            if hi < r["rm"] or mp is None or not 0.02 <= mp <= 0.98:
                continue
            p = bucket_p(r["pred"]["P3"], sd, lo, hi, r["unit"], r["rm"])
            if abs(p - mp) < EDGE:
                continue
            yes = p > mp
            out.append(dict(city=r["city"], day=r["day"], key=r["key"], p=p, mid=mp, won=int(won), yes=yes,
                            v=(won - mp) if yes else (mp - won), season=season(r["day"]), half=half(r["day"])))
    print(f"{len(ev)} city-days at {T}:00 with the method ({min(r['day'] for r in ev)}..{max(r['day'] for r in ev)}); "
          f"{len(out)} picks")
    return out


def summary(s):
    if len(s) < 5:
        return None
    a = tk.clustered_mean([x["v"] for x in s], [x["key"] for x in s])
    y = [x for x in s if x["yes"]]
    frame = (f"YES picks: says {np.mean([x['p'] for x in y]):.0%} → won {np.mean([x['won'] for x in y]):.0%}, "
             f"mid {np.mean([x['mid'] for x in y]):.0%} (n{len(y)})") if y else "no YES picks"
    return dict(n=len(s), days=len({x["key"] for x in s}), mean=a["mean"], t=a["t"], frame=frame,
                at_ask=float(np.mean([x["v"] - 0.02 for x in s])))


def fmt(r):
    return (f"{100 * r['mean']:+5.1f}¢ t{r['t']:+5.2f} n{r['n']:4} ({r['days']} days) | +2¢ cost: "
            f"{100 * r['at_ask']:+5.1f}¢ | {r['frame']}") if r else "too few"


def analyse(all_dir):
    out = picks(all_dir)
    print("\nAll cities pooled:")
    for h in ("discovery", "confirmation"):
        print(f"  {h:12} {fmt(summary([x for x in out if x['half'] == h]))}")
    print("\nBar 1 — pre-registered group A, pooled per season (≥ +2¢ and t ≥ 2 in both halves):")
    for sea, grp in (("summer", SUMMER_A), ("autumn", AUTUMN_A)):
        res = {h: summary([x for x in out if x["season"] == sea and x["city"] in grp and x["half"] == h])
               for h in ("discovery", "confirmation")}
        ok = all(r and r["mean"] >= 0.02 and r["t"] >= 2 for r in res.values())
        for h, r in res.items():
            print(f"  {sea} A {h:12} {fmt(r)}")
        print(f"  → {sea} A {'PASSES' if ok else 'fails'}")
        rest = {h: summary([x for x in out if x["season"] == sea and x["city"] not in grp and x["half"] == h])
                for h in ("discovery", "confirmation")}
        for h, r in rest.items():
            print(f"    (the other cities, {sea}, {h}: {fmt(r)})")
    print("\nBar 2 — single city × season cells: discovery (≥ +3¢, t ≥ 2) → confirmation (≥ +3¢, t ≥ 2):")
    cells = sorted({(x["city"], x["season"]) for x in out})
    passed = []
    for c, sea in cells:
        d = summary([x for x in out if x["city"] == c and x["season"] == sea and x["half"] == "discovery"])
        if d and d["mean"] >= 0.03 and d["t"] >= 2:
            k = summary([x for x in out if x["city"] == c and x["season"] == sea and x["half"] == "confirmation"])
            ok = bool(k and k["mean"] >= 0.03 and k["t"] >= 2)
            passed.append((c, sea, ok))
            print(f"  {c:14} {sea}: discovery {fmt(d)}")
            print(f"  {'':14} {'':6}  confirmation {fmt(k)}  → {'PASSES' if ok else 'fails'}")
    n_cells = sum(1 for c, sea in cells if summary([x for x in out if x["city"] == c and x["season"] == sea
                                                     and x["half"] == "discovery"]))
    print(f"  {len(passed)} of {n_cells} cells passed discovery (~{0.023 * n_cells:.1f} expected by chance); "
          f"{sum(ok for *_, ok in passed)} confirmed")


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare(*sys.argv[2:5])
    else:
        analyse(sys.argv[2])
