"""Latency decay, sample size, money per month. Run: botvenv/bin/python mispar_tmp/a3.py (cwd=scratchpad)"""
import json, sys, numpy as np, statistics as st
sys.path.insert(0, "/home/user/TheBossBot-W/weather-arb-bot/docs/team/mispar")
import stats_toolkit as tk
u = json.load(open("sensor_crossings.json"))
meta = json.load(open("ph/ph_meta.json")); z = np.load("ph/ph_series.npz")
won = {(m["city"], m["day"], m["bucket"]): m["yes_won"] for m in meta}
tok = {(m["city"], m["day"], m["bucket"]): m["token"] for m in meta}
def mid(e, t):
    k = tok[(e['city'], e['day'], e['bucket'])]; tt, pp = z["t_" + k], z["p_" + k]
    i = np.searchsorted(tt, t, side="right") - 1
    return None if i < 0 else float(pp[i])
print("expected max |t| among 100 null tests:", round(tk.expected_max_abs_t(100), 2))
for mg in (1, 0):
    um = [e for e in u if e["margin"] == mg]
    W = [0 if won[(e['city'], e['day'], e['bucket'])] else 1 for e in um]
    cl = [e["city"] + e["day"] for e in um]
    print(f"=== margin {mg}  n={len(um)}  ({len(um)/25*30:.0f}/month at 11 cities)")
    row = []
    for lag in (1, 2, 3, 5, 10, 15, 20, 30):
        v = []; c = []
        for e, w, k in zip(um, W, cl):
            p = mid(e, e["t"] + 60 * lag)
            if p is not None: v.append(w - (1 - p)); c.append(k)
        r = tk.clustered_mean(v, c); row.append(f"+{lag}m {100*r['mean']:+.1f}¢(t{r['t']:.1f})")
    print("  settled edge at the mid by entry delay:", "  ".join(row))
    v = [w - (1 - e["p1"]) for e, w in zip(um, W)]
    sd = st.pstdev(v); r = tk.clustered_mean(v, cl); de = (r["se"] / (sd / len(v) ** 0.5)) ** 2
    print(f"  per-share sd {sd:.3f}; design effect (clustered/iid var) {de:.2f}")
    for edge in (0.04, 0.06, 0.08):
        n = tk.required_n(edge, sd); print(f"    net edge {100*edge:.0f}¢: n={n} iid, x DE = {n*de:.0f} crossings = {n*de/(len(um)/25):.0f} days at 11 cities")
    for cost in (0.03, 0.05):
        for lagk in ("p1", "p5"):
            for stake in (25, 50):
                prof = []
                for e, w in zip(um, W):
                    pno = 1 - e[lagk] + cost
                    if pno >= 0.995: continue
                    prof.append(stake / pno * (w - pno))
                print(f"    cost {100*cost:.0f}¢ entry {lagk} stake ${stake}: profit/crossing ${np.mean(prof):.2f} (ROI {np.mean(prof)/stake:+.1%}), per month ${np.mean(prof)*len(um)/25*30:,.0f}")
