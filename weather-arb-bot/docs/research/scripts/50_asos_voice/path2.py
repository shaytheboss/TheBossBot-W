import json, sys, numpy as np
phdir = sys.argv[-1]
meta = json.load(open(f"{phdir}/ph_meta.json")); z = np.load(f"{phdir}/ph_series.npz")
tok = {(m["city"], m["day"], m["bucket"]): m["token"] for m in meta}
def mid(tk, t):
    k = f"t_{tk}"
    if k not in z.files: return None
    tt, pp = z[k], z[f"p_{tk}"]; i = np.searchsorted(tt, t, side="right") - 1
    return None if i < 0 else float(pp[i])
u = []
for f in sys.argv[1:-1]: u += json.load(open(f))
lags = list(range(-2, 11))
rows = [e for e in u if (e["to_next"] is None or e["to_next"] >= 12)]
print("crossings >=12 min before next routine report, both margins pooled; mean YES (¢) by minute after crossing")
for mod in range(5):
    acc = {l: [] for l in lags}
    for e in rows:
        if (e["t"] // 60) % 5 != mod: continue
        tk = tok[(e["city"], e["day"], e["bucket"])]
        v = [mid(tk, e["t"] + 60 * l) for l in lags]
        if all(x is not None for x in v):
            for l, x in zip(lags, v): acc[l].append(x)
    print(f"t mod 5 = {mod} n={len(acc[0]):3}", " ".join(f"{100*np.mean(acc[l]):5.1f}" for l in lags))
print("lags:", lags)
