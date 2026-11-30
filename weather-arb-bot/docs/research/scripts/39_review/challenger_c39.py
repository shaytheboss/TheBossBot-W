"""The Challenger's checks of `39_` (R-2026-11-30a, C-2026-11-30a).

Re-uses `39_`'s rows and adds: the pre-check's significance (clustered by date)
at 10:00 and 11:00; the morning-best model against a *random single* model
(the fair baseline for "pick one model"); a soft-weighted mean (weights
exp(−a²/2)); everything split by model spread terciles; and C2 plus the
edge ≥ 10¢ trades on the high-spread tercile (tercile cut chosen on this data).

    python -I 39_review/challenger_c39.py <DATA> <path to docs/research/scripts>
"""
import sys, math, statistics as st
from collections import defaultdict
from datetime import timedelta
import numpy as np
DATA = sys.argv[1]; SCR = sys.argv[2]
sys.argv = ["x", DATA]; sys.path.insert(0, SCR)
from importlib import import_module
m = import_module("39_morning_model_error"); tk = m.tk

rows = m.build_rows()
# replicate add_predictors but keep b, a per model
hist = defaultdict(list); kpool = defaultdict(list)
for r in sorted(rows, key=lambda r: (r["day"], r["city"], r["T"])):
    city, T, day = r["city"], r["T"], r["day"]
    maxes = {k: v[0] for k, v in r["per"].items()}; errs = {k: v[1] for k, v in r["per"].items()}
    b, a, ok = {}, {}, True
    for k in maxes:
        ph = [x for x in hist[(city, T, k)] if day - timedelta(days=14) <= x[0] < day]
        if len(ph) < 5: ok = False; b[k] = a[k] = 0.0
        else: b[k] = st.mean(x[1] for x in ph); a[k] = errs[k] - st.mean(x[2] for x in ph)
    kp = [x for x in kpool[T] if x[0] < day]
    if len(kp) >= 100:
        xa, ya = np.array([x[1] for x in kp]), np.array([x[2] for x in kp]); kk = float(np.clip((xa*ya).sum()/max((xa*xa).sum(),1e-9),0,1.5))
    else: kk = 0.5
    r.update(ok=ok, b=b, a=a, maxes=maxes, k=kk)
    adj = {k: maxes[k] + b[k] for k in maxes}
    r["adj"] = adj
    r["P0"] = st.mean(adj.values()); r["P3"] = st.mean(adj[k] + kk*a[k] for k in maxes)
    best = min(a, key=lambda k: abs(a[k])); r["P1"] = adj[best]
    # soft weights by morning anomaly (s = 1 C)
    w = {k: math.exp(-a[k]**2/2) for k in maxes}; r["Psoft"] = sum(w[k]*adj[k] for k in maxes)/sum(w.values())
    r["single"] = st.mean(abs(adj[k] - r["actual_c"]) for k in maxes)  # expected MAE of one random model
    r["spread"] = float(np.std(list(adj.values())))
    if ok:
        xs = [abs(a[k]) for k in maxes]; ys = [abs(r["actual_c"] - adj[k]) for k in maxes]
        rx, ry = np.argsort(np.argsort(xs)), np.argsort(np.argsort(ys))
        r["rank"] = float(np.corrcoef(rx, ry)[0,1]) if np.std(rx) and np.std(ry) else None
    for k in maxes:
        if ok: kpool[T].append((day, a[k], r["actual_c"] - maxes[k] - b[k]))
        hist[(city, T, k)].append((day, r["actual_c"] - maxes[k], errs[k]))
ev = [r for r in rows if r["ok"]]

for T in (10, 11):
    sub = [r for r in ev if r["T"] == T and r.get("rank") is not None]
    res = tk.clustered_mean([r["rank"] for r in sub], [r["day"] for r in sub])
    print(f"T={T} pre-check rank corr mean {res['mean']:+.3f} t {res['t']:+.2f} (clustered by date) n{len(sub)}")
    sub = [r for r in ev if r["T"] == T]
    d = [abs(r["P1"]-r["actual_c"]) - r["single"] for r in sub]
    res = tk.clustered_mean(d, [r["key"] for r in sub])
    print(f"  P1 (morning-best model) minus a random single model: {res['mean']:+.3f} C t {res['t']:+.2f}")
    d = [abs(r["Psoft"]-r["actual_c"]) - abs(r["P0"]-r["actual_c"]) for r in sub]
    res = tk.clustered_mean(d, [r["key"] for r in sub])
    print(f"  soft-weighted minus P0: {res['mean']:+.3f} C t {res['t']:+.2f}")
    q = np.quantile([r["spread"] for r in sub], [1/3, 2/3])
    for lab, cond in (("low", lambda s: s < q[0]), ("mid", lambda s: q[0] <= s < q[1]), ("high", lambda s: s >= q[1])):
        ss = [r for r in sub if cond(r["spread"])]
        out = []
        for p in ("P1", "P3", "Psoft"):
            d = [abs(r[p]-r["actual_c"]) - abs(r["P0"]-r["actual_c"]) for r in ss]
            res = tk.clustered_mean(d, [r["key"] for r in ss]); out.append(f"{p}-P0 {res['mean']:+.3f} t{res['t']:+.1f}")
        print(f"  spread {lab} (sd {'<' if lab=='low' else '>='}{q[0] if lab!='high' else q[1]:.2f}) n{len(ss)} P0 MAE {np.mean([abs(r['P0']-r['actual_c']) for r in ss]):.2f}: " + ", ".join(out))

# C2 and trades on the high-spread tercile (pre-stated before seeing Step A slices: disagreement days)
import json, os
meta = json.load(open(os.path.join(DATA, "ph", "ph_meta.json"))); z = np.load(os.path.join(DATA, "ph", "ph_series.npz"))
buckets = defaultdict(dict)
for x in meta: buckets[(x["city"], x["day"])][x["bucket"]] = (m.parse_bucket(x["bucket"]), x["token"], x["yes_won"])
def mid(tok, t):
    k = f"t_{tok}"
    if k not in z.files: return None
    tt, pp = z[k], z[f"p_{tok}"]; i = np.searchsorted(tt, t, side="right") - 1
    return None if i < 0 else float(pp[i])
def bucket_p(mu, sd, lo, hi, unit, rm):
    f = (lambda v: (v - 32) * 5 / 9) if unit == "F" else (lambda v: v)
    cdf = lambda v: 0.5 * (1 + math.erf((f(v) - mu) / (sd * math.sqrt(2))))
    floor = rm - 0.5 if rm > -999 else -1e9
    lo_e, hi_e = max(lo - 0.5, floor), hi + 0.5
    if hi_e <= lo_e: return 0.0
    return max(0.0, cdf(hi_e) - cdf(lo_e)) / max(1e-9, 1 - cdf(floor))
resid = defaultdict(list)
for r in sorted(ev, key=lambda r: r["day"]):
    r["sig"] = {}
    for p in ("P0", "P3", "Psoft"):
        prev = [x[1] for x in resid[(p, r["T"])] if x[0] < r["day"]]
        r["sig"][p] = max(0.5, float(np.std(prev))) if len(prev) >= 60 else None
    for p in ("P0", "P3", "Psoft"): resid[(p, r["T"])].append((r["day"], r["actual_c"] - r[p]))
for T in (10, 11):
    sub = [r for r in ev if r["T"] == T]
    q2 = np.quantile([r["spread"] for r in sub], 2/3)
    for lab, ss in (("all", sub), ("high", [r for r in sub if r["spread"] >= q2])):
        for p in ("P3", "Psoft"):
            v, cl, tr, tcl = [], [], [], []
            for r in ss:
                if r["sig"]["P0"] is None or r["sig"][p] is None: continue
                for (lo, hi), tok, won in buckets.get(r["key"], {}).values():
                    mp = mid(tok, r["tT"] + 60)
                    if hi < r["rm"] or mp is None or not 0.02 <= mp <= 0.98: continue
                    pp = bucket_p(r[p], r["sig"][p], lo, hi, r["unit"], r["rm"])
                    x = pp - bucket_p(r["P0"], r["sig"]["P0"], lo, hi, r["unit"], r["rm"])
                    if abs(x) >= 0.03: v.append(math.copysign(1, x) * (won - mp)); cl.append(r["key"])
                    if pp - mp >= 0.10: tr.append(won - mp - 0.02); tcl.append(r["key"])
                    elif mp - pp >= 0.10: tr.append(mp - won - 0.02); tcl.append(r["key"])
            a = tk.clustered_mean(v, cl); b = tk.clustered_mean(tr, tcl)
            print(f"T={T} {lab:4} {p:5} C2(>=3pts) {100*a['mean']:+.1f}c t{a['t']:+.1f} n{len(v)} | edge>=10c trades {100*b['mean']:+.1f}c t{b['t']:+.1f} n{len(tr)} days{len(set(tcl))}")
