"""Equal-dollar ROI with cluster bootstrap CI, capped NO price. Run: botvenv/bin/python mispar_tmp/a4.py (cwd=scratchpad)"""
import json, sys, numpy as np
sys.path.insert(0, "/home/user/TheBossBot-W/weather-arb-bot/docs/team/mispar")
import stats_toolkit as tk
u = json.load(open("sensor_crossings.json"))
meta = json.load(open("ph/ph_meta.json"))
won = {(m["city"], m["day"], m["bucket"]): m["yes_won"] for m in meta}
for mg in (1, 0):
    um = [e for e in u if e["margin"] == mg]
    for lagk in ("p1", "p5"):
        for cost in (0.03, 0.05):
            sh, roi, cl = [], [], []
            for e in um:
                if e[lagk] is None: continue
                w = 0 if won[(e['city'], e['day'], e['bucket'])] else 1
                pno = min(0.99, 1 - e[lagk] + cost)
                sh.append(w - pno); roi.append((w - pno) / pno); cl.append(e["city"] + e["day"])
            r1 = tk.clustered_mean(sh, cl); r2 = tk.clustered_mean(roi, cl)
            lo, hi = tk.cluster_bootstrap_ci(roi, cl, b=3000)
            print(f"margin {mg} {lagk} cost {100*cost:.0f}¢: per share {100*r1['mean']:+.1f}¢ (t {r1['t']:.1f}); "
                  f"per $ staked {r2['mean']:+.1%} boot95 [{lo:+.1%}, {hi:+.1%}]  -> $25/crossing x {len(um)/25*30:.0f}/mo = ${25*r2['mean']*len(um)/25*30:,.0f}/mo")
