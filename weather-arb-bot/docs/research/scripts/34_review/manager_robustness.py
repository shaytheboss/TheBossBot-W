import json, sys, statistics as st
from collections import defaultdict
sys.path.insert(0, "/home/user/TheBossBot-W/weather-arb-bot/docs/team/mispar")
import stats_toolkit as tk
u = json.load(open("sensor_crossings.json"))
def show(name, rows, px="p1", cost=0.0):
    if not rows: print(f"  {name}: none"); return
    vals = [(e["dead"] - (1 - e[px]) - cost) for e in rows if e[px] is not None]
    cl = [e["city"] + e["day"] for e in rows if e[px] is not None]
    r = tk.clustered_mean(vals, cl)
    print(f"  {name:48} n={len(vals):4} clusters={len(set(cl)):3} dead={st.mean(e['dead'] for e in rows):.1%} "
          f"edge {100*r['mean']:+.1f}¢ (t {r['t']:.2f})")
print(tk.clustered_mean.__doc__.splitlines()[0] if tk.clustered_mean.__doc__ else "")
for m in (0, 1):
    um = [e for e in u if e["margin"] == m]
    print(f"margin {m}°F")
    show("all, at +1 min mid", um)
    show("all, at +1 min, minus 2¢ half-spread", um, cost=0.02)
    show("all, at +5 min mid", um, "p5")
    show("all, at +10 min mid", um, "p10")
    show("2–13 Nov", [e for e in um if e["day"] <= "2026-11-13"])
    show("14–26 Nov", [e for e in um if e["day"] > "2026-11-13"])
    show(">= 10 min before the next routine report", [e for e in um if e["to_next"] is None or e["to_next"] >= 10])
    show(">= 10 min before next report, +5 min mid", [e for e in um if e["to_next"] is None or e["to_next"] >= 10], "p5")
    show("< 10 min before the next routine report", [e for e in um if e["to_next"] is not None and e["to_next"] < 10])
    show("YES >= 0.10 at +1 min", [e for e in um if e["p1"] >= 0.10])
    by = defaultdict(list)
    for e in um: by[e["city"]].append(e)
    print("   per city edge ¢ (n):", {c: (round(100*st.mean(x["dead"]-(1-x["p1"]) for x in es),1), len(es)) for c, es in sorted(by.items())})
