import json, sys, numpy as np
sys.path.insert(0, "/home/user/TheBossBot-W/weather-arb-bot/docs/team/mispar")
import stats_toolkit as tk
cross, phdir = sys.argv[1], sys.argv[2]
meta = json.load(open(f"{phdir}/ph_meta.json")); z = np.load(f"{phdir}/ph_series.npz")
tok = {(m["city"], m["day"], m["bucket"]): m["token"] for m in meta}
def mid(tk_, t):
    k = f"t_{tk_}"
    if k not in z.files: return None
    tt, pp = z[k], z[f"p_{tk_}"]; i = np.searchsorted(tt, t, side="right") - 1
    return None if i < 0 else float(pp[i])
u = json.load(open(cross))
for m in (0, 1):
    out = []
    for L in (1, 2, 3, 4, 5):
        vals, cl = [], []
        for e in u:
            if e["margin"] != m: continue
            p = mid(tok[(e["city"], e["day"], e["bucket"])], e["t"] + 60 * L)
            if p is None: continue
            vals.append(e["dead"] - (1 - p) - 0.03); cl.append(e["city"] + e["day"])
        r = tk.clustered_mean(vals, cl)
        out.append(f"+{L}m {100*r['mean']:+.1f} (t {r['t']:.1f})")
    print(f"margin {m} n={len(vals)}, 3c over mid:", "  ".join(out))
