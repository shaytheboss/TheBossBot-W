"""Hong Kong: does the price collapse on the 10-minute cycle of HKO's open data? (R-2026-12-17a)

For every Hong Kong bucket that resolved NO, the first minute its YES mid fell below 5¢ after being
≥ 20¢ in the previous 30 min (06–20 HKT), from `04_`'s minute prices; counted by minute of the
10-minute cycle and of the hour. HKO publishes its 10-minute file ~8 min after the data time
(`51_hko_poll.sh`), so collapses at minutes 7–9 mean the market trades on that file.

    python -I 51_hk_price_timing.py <DATA with ph/>
"""
import json, os, sys
from collections import Counter
from datetime import datetime, timezone, timedelta
import numpy as np
S = sys.argv[1]
meta = [x for x in json.load(open(os.path.join(S, "ph", "ph_meta.json"))) if x["city"] == "hong-kong"]
z = np.load(os.path.join(S, "ph", "ph_series.npz"))
HKT = timezone(timedelta(hours=8))
drops, rises = [], []
for x in meta:
    k = f"t_{x['token']}"
    if k not in z.files:
        continue
    tt, pp = z[k], z[f"p_{x['token']}"]
    for i in range(len(tt)):
        lt = datetime.fromtimestamp(int(tt[i]), HKT)
        if not (6 <= lt.hour < 20) or lt.date().isoformat() != x["day"]:
            continue
        back = (tt >= tt[i] - 1800) & (tt < tt[i])
        if not back.any():
            continue
        if not x["yes_won"] and pp[i] < 0.05 and pp[back].max() >= 0.20:
            drops.append(lt); break
for name, ev in (("YES collapses (≥20¢ → <5¢ within 30 min), dead buckets", drops),):
    print(f"{name}: {len(ev)} on {len({e.date() for e in ev})} days")
    print("  minute of the 10-min cycle:", sorted(Counter(e.minute % 10 for e in ev).items()))
    print("  minute of the hour (5-min bins):", sorted(Counter(e.minute // 5 * 5 for e in ev).items()))
    print("  hour (HKT):", sorted(Counter(e.hour for e in ev).items()))
