"""Mr. Mispar's numbers for the 29.11 post-mortem (R-2026-11-29d): what a Real-track
confidence band is worth against the price, Brier scores, the confidence-vs-price gap by band.

    python -I 23_realtrack_confidence_vs_price.py <DATA>/rt_in/rt.csv
"""
import os
import csv, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "team", "mispar"))
import stats_toolkit as T
from collections import Counter, defaultdict
rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8-sig")))
S = []
for r in rows:
    if r["Result"].endswith("Open"): continue
    won = 1 if "Won" in r["Result"] else 0
    ask = float(r["Price"].rstrip("¢"))/100
    bid = float(r["Bid"].rstrip("¢"))/100 if r["Bid"] not in ("—","") else None
    conf = float(r["Conf."].rstrip("%"))/100
    mid = (ask+bid)/2 if bid is not None else ask
    S.append(dict(won=won, ask=ask, mid=mid, conf=conf, pnl=won-ask, mkt=r["City"]+r["Event date"],
                  day=r["Event date"], t=r["Bought (UTC)"], city=r["City"]))
print("settled", len(S), "markets", len({s['mkt'] for s in S}), "days", len({s['day'] for s in S}))
def rep(name, sub):
    if not sub: print(name, "n=0"); return
    k=sum(s['won'] for s in sub); n=len(sub)
    lo,hi=T.wilson_ci(k,n)
    pa=sum(s['ask'] for s in sub)/n; pm=sum(s['mid'] for s in sub)/n; pc=sum(s['conf'] for s in sub)/n
    cm=T.clustered_mean([s['pnl'] for s in sub],[s['mkt'] for s in sub])
    bt=T.cluster_bootstrap_ci([s['pnl'] for s in sub],[s['mkt'] for s in sub])
    print(f"{name:22s} n={n:3d} mk={len({s['mkt'] for s in sub}):3d} won {k}/{n}={k/n:.1%} [{lo:.1%},{hi:.1%}] conf {pc:.1%} ask {pa:.3f} mid {pm:.3f} "
          f"pnl@ask {cm['mean']*100:+.1f}c t={cm['t']:+.2f} boot[{bt[0]*100:+.1f},{bt[1]*100:+.1f}]")
print({k:v for k,v in T.clustered_mean([s['pnl'] for s in S],[s['mkt'] for s in S]).items()})
rep("all", S)
rep("conf 95-96", [s for s in S if 0.945<=s['conf']<=0.965])
rep("conf 95-96 ask>=70", [s for s in S if 0.945<=s['conf']<=0.965 and s['ask']>=0.70])
rep("conf 95-97", [s for s in S if s['conf']>=0.945])
rep("conf 91-94", [s for s in S if s['conf']<0.945])
rep("ask>=70", [s for s in S if s['ask']>=0.70])
rep("ask<70", [s for s in S if s['ask']<0.70])
for s in S: s['gap']=s['conf']-s['mid']
for lo_,hi_ in [(0,.15),(.15,.20),(.20,.25),(.25,.30),(.30,1)]:
    rep(f"gap {lo_*100:.0f}-{hi_*100:.0f}pp", [s for s in S if lo_<=s['gap']<hi_])
# residual vs gap: won - mid regressed on gap (cluster-robust via clustered means by tercile is crude) -> OLS slope with cluster SE
import math
x=[s['gap'] for s in S]; y=[s['won']-s['mid'] for s in S]; g=[s['mkt'] for s in S]
n=len(x); xb=sum(x)/n; yb=sum(y)/n
sxx=sum((a-xb)**2 for a in x); b=sum((a-xb)*(c-yb) for a,c in zip(x,y))/sxx; a0=yb-b*xb
cl=defaultdict(float)
for xi,yi,gi in zip(x,y,g): cl[gi]+=(xi-xb)*(yi-a0-b*xi)
G=len(cl); V=sum(v*v for v in cl.values())/sxx**2*G/(G-1)*(n-1)/(n-2)
print(f"slope (won-mid) on gap: {b:+.3f} per 1.0 gap, se {math.sqrt(V):.3f}, t {b/math.sqrt(V):+.2f}, G={G}, gap range {min(x):.2f}-{max(x):.2f} mean {xb:.3f}")
# calibration vs mid
rep_c=T.calibration_table([s['mid'] for s in S],[s['won'] for s in S],edges=(0,.5,.6,.7,.8,.9,1.0001))
for row in rep_c: print("mid-cal", row)
print("brier mid", round(T.brier([s['mid'] for s in S],[s['won'] for s in S]),4), "brier conf", round(T.brier([s['conf'] for s in S],[s['won'] for s in S]),4))
# rate of >=70 buys per day
days=sorted({r['Bought (UTC)'][:5] for r in rows}); print("buy days UTC", days[0], days[-1], len(days))
print("all buys>=70", sum(1 for r in rows if float(r['Price'].rstrip('¢'))>=70), "of", len(rows))
