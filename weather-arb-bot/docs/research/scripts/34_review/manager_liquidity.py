import json, glob, re, sys, statistics as st
sys.argv = ["x", "."]
sys.path.insert(0, "/home/user/TheBossBot-W/weather-arb-bot/docs/research/scripts")
from importlib import import_module
pb = import_module("16_speci_settlement_check").parse_bucket
idx = {}
for p in glob.glob("trades_rcpt/*.json"):
    rows = json.load(open(p))
    if not rows: continue
    m = re.search(r" be (?:between )?(.+?) on November", rows[0]["title"])
    if m: idx[(rows[0]["event_slug"], pb(m.group(1)))] = rows
u = [e for e in json.load(open("sensor_crossings.json")) if e["margin"] == 1 and e["dead"]]
found = 0; vols = []; gaps = []; nwin = 0
for e in u:
    d = int(e["day"][-2:])
    slug = f"highest-temperature-in-{e['city']}-on-november-{d}-2026"
    rows = idx.get((slug, pb(e["bucket"])))
    if rows is None: continue
    found += 1
    w = [t for t in rows if e["t"] <= t["timestamp"] < e["t"] + 600]
    yes = [(t["price"] if t["outcome"] == "Yes" else 1 - t["price"], t["size"]) for t in w]
    if yes:
        nwin += 1
        usd = sum(s * (1 - y) for y, s in yes)        # $ value on the NO side
        vols.append(usd)
        vw = sum(y * s for y, s in yes) / sum(s for _, s in yes)
        gaps.append(vw - e["p1"])
print(f"dead crossings (margin 1): {len(u)}; trade lists found: {found}; with ≥1 trade in the 10 min after: {nwin}")
print(f"  NO-side $ traded in those 10 min: median {st.median(vols):.0f}, mean {st.mean(vols):.0f}")
print(f"  volume-weighted YES trade price − YES mid at +1 min: median {st.median(gaps):+.3f}, mean {st.mean(gaps):+.3f}")
