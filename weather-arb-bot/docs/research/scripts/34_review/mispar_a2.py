"""Execution check: taker trades right after each dead crossing. Run: botvenv/bin/python mispar_tmp/a2.py (cwd=scratchpad)"""
import json, glob, re, sys, statistics as st, numpy as np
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
u = json.load(open("sensor_crossings.json"))
for mg in (1, 0):
    print(f"=== margin {mg}, dead crossings only (no trade data for live buckets)")
    for w0, w1 in ((0, 120), (0, 300), (60, 300)):
        nb, yb, both, nusd, nsh, nbuy_any = [], [], [], [], [], 0
        for e in u:
            if e["margin"] != mg or not e["dead"]: continue
            rows = idx.get((f"highest-temperature-in-{e['city']}-on-november-{int(e['day'][-2:])}-2026", pb(e["bucket"])))
            if rows is None: continue
            w = [r for r in rows if e["t"] + w0 <= r["timestamp"] < e["t"] + w1]
            no_buys = [((r["price"] if r["outcome"] == "No" else 1 - r["price"]), r["size"]) for r in w
                       if (r["side"], r["outcome"]) in (("BUY", "No"), ("SELL", "Yes"))]
            yes_buys = [((r["price"] if r["outcome"] == "Yes" else 1 - r["price"]), r["size"]) for r in w
                        if (r["side"], r["outcome"]) in (("BUY", "Yes"), ("SELL", "No"))]
            if no_buys:
                vw = sum(p * s for p, s in no_buys) / sum(s for _, s in no_buys)
                nb.append(vw - (1 - e["p1"])); nusd.append(sum(p * s for p, s in no_buys))
                # shares bought within 3c of the NO mid
                nsh.append(sum(p * s for p, s in no_buys if p <= 1 - e["p1"] + 0.03))
            if yes_buys:
                vy = sum(p * s for p, s in yes_buys) / sum(s for _, s in yes_buys); yb.append(vy - e["p1"])
            if no_buys and yes_buys: both.append((nb[-1] + yb[-1]) / 2)
        print(f"  window t+{w0}..t+{w1}s: crossings with taker NO-buys {len(nb)}; NO paid - NO mid(+1): median {100*np.median(nb):+.1f}¢ mean {100*np.mean(nb):+.1f}¢;"
              f" YES paid - YES mid: median {100*np.median(yb):+.1f}¢ (n {len(yb)}); drift-cancelled half-spread (both sides, n {len(both)}): median {100*np.median(both):+.1f}¢ mean {100*np.mean(both):+.1f}¢")
        print(f"     NO-side $ taken: median {np.median(nusd):.0f}, quartiles {np.percentile(nusd,25):.0f}/{np.percentile(nusd,75):.0f}; $ taken within 3¢ of mid: median {np.median(nsh):.0f}, mean {np.mean(nsh):.0f}")
