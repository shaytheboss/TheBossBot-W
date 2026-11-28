"""Mr. Mispar's statistical review of the SPECI check (R-2026-11-28d): rule
verification intervals, monthly exposure, edge after SPECI crossings by slice with
multiple-testing correction, sample sizes. Input: the JSON written by script 16.

    python -I 17_speci_stats_review.py <DATA>/speci_check.json
"""
import os
import sys, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "team", "mispar"))
from stats_toolkit import *
d = json.load(open(sys.argv[1]))
ev = d["events"]; sp = [e for e in ev if e["kind"] == "SPECI"]

print("== Q1 rule verification")
print("routine-only mismatch 0/1142: CP95", clopper_pearson(0, 1142), "Wilson", wilson_ci(0, 1142))
print("all-reports mismatch 7/1142: CP95", clopper_pearson(7, 1142))
print("conditional on SPECI present 0/356 CP95", clopper_pearson(0, 356))
print("McNemar exact, 7 discordant all one way: two-sided p =", 2 * 0.5 ** 7, " one-sided", 0.5 ** 7)
print("discordant-only rule error 0/7 CP95", clopper_pearson(0, 7))

print("== Q2 exposure")
r = 7 / 1142; lo, hi = clopper_pearson(7, 1142)
for days in (30, 30.4375):
    m = 48 * days
    print(f"48 cities x {days} d = {m:.0f} city-days: E={m*r:.2f}  95% [{m*lo:.2f}, {m*hi:.2f}]")
sb5 = [e for e in d["diff_days"]]
y5 = [x["path"]["5"][0] for x in sb5]; n5 = [x["path"]["5"][1] for x in sb5]
print("7 diff days: SPECI-bucket YES mid +5m mean", fmean(y5), " rule-bucket NO (1-YES) mean", 1 - fmean(n5))

print("== Q3 edge after SPECI crossing (P&L per share at mid; positive = that side wins)")
def cl(e): return e["city"] + e["day"]
slices = {
    "all": lambda e: True,
    "exMX": lambda e: e["city"] != "mexico-city",
    "MXonly": lambda e: e["city"] == "mexico-city",
    "h<12": lambda e: e["hour"] < 12,
    "h12-15": lambda e: 12 <= e["hour"] <= 15,
    "h>=16": lambda e: e["hour"] >= 16,
}
rows = []
for sname, f in slices.items():
    s = [e for e in sp if f(e)]
    for t in ("5", "15"):
        # crossed-into bucket: buy YES (P&L won - p); NO is the negative
        v = [(1.0 if e["won"] else 0.0) - e["p" + t] for e in s]
        r1 = clustered_mean(v, [cl(e) for e in s])
        k = sum(e["won"] for e in s)
        rows.append((sname, "crossed YES", t, len(s), r1["clusters"], k, fmean(e["p"+t] for e in s), r1))
        v2 = [(1.0 if e["cur_won"] else 0.0) - e["cur_p" + t] for e in s]
        r2 = clustered_mean(v2, [cl(e) for e in s])
        k2 = sum(e["cur_won"] for e in s)
        rows.append((sname, "rmax YES", t, len(s), r2["clusters"], k2, fmean(e["cur_p"+t] for e in s), r2))
fam = [r for r in rows if r[0] != "MXonly"]
pv = [r[7]["p_two_sided"] for r in fam]
hp = holm(pv)
hmap = {id(r): h for r, h in zip(fam, hp)}
for r in rows:
    s, b, t, n, g, k, p, res = r
    ci = res.get("ci95", (float('nan'),)*2)
    print(f"{s:7s} {b:11s} +{t:>2}m n={n:3d} G={g:3d} won {k:3d} ({k/n:.3f}) mid {p:.3f} pnl {res['mean']:+.4f} "
          f"CI [{ci[0]:+.3f},{ci[1]:+.3f}] t {res['t']:+.2f} p {res['p_two_sided']:.3f} holm {hmap.get(id(r), float('nan')):.3f}")
print("family size", len(fam), "expected_max_abs_t", expected_max_abs_t(len(fam)), " with 1m too (30):", expected_max_abs_t(30))
s = sp
for t in ("5", "15"):
    v = [(1.0 if e["won"] else 0.0) - e["p"+t] for e in s]
    print("bootstrap crossed YES +%sm" % t, cluster_bootstrap_ci(v, [cl(e) for e in s]))
    v2 = [(1.0 if e["cur_won"] else 0.0) - e["cur_p"+t] for e in s]
    print("bootstrap rmax YES +%sm" % t, cluster_bootstrap_ci(v2, [cl(e) for e in s]))

print("== Q4 sample size")
v = [(1.0 if e["won"] else 0.0) - e["p5"] for e in sp]
from statistics import pstdev
sd = pstdev(v); res = clustered_mean(v, [cl(e) for e in sp])
deff = (res["se"] ** 2) / (sd ** 2 / len(v))
print("crossed: sd", sd, "naive se", sd / len(v) ** .5, "cluster se", res["se"], "deff", deff)
v2 = [(1.0 if e["cur_won"] else 0.0) - e["cur_p5"] for e in sp]
sd2 = pstdev(v2); res2 = clustered_mean(v2, [cl(e) for e in sp]); deff2 = res2["se"]**2/(sd2**2/len(v2))
print("rmax: sd", sd2, "deff", deff2)
rate = 114 / 1142 * 48 * 30.4375
print("SPECI crossing events per month at 48 cities:", rate)
for name, s_, de in (("crossed", sd, deff), ("rmax", sd2, deff2)):
    for edge in (0.03, 0.06):
        n = required_n(edge, s_); ne = n * max(1, de)
        print(f"{name} edge {edge}: n={n} independent; x deff -> {ne:.0f} events = {ne/rate:.1f} months")
print("bets_needed_for_edge(0.23,0.03)", bets_needed_for_edge(0.23, 0.03), " (0.05,0.03)", bets_needed_for_edge(0.05, 0.03))
