"""Mr. Mispar: the 29.11 post-mortem follow-up (regression of result on the confidence gap).

    python -I 24_realtrack_gap_regression.py <DATA>/rt_in/rt.csv
"""
import os
import csv, sys, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "team", "mispar"))
import stats_toolkit as T
from collections import defaultdict
rows=[r for r in csv.DictReader(open(sys.argv[1],encoding="utf-8-sig")) if not r["Result"].endswith("Open")]
S=[]
for r in rows:
    a=float(r["Price"].rstrip("¢"))/100; b=float(r["Bid"].rstrip("¢"))/100
    S.append(dict(won=int("Won" in r["Result"]),mid=(a+b)/2,conf=float(r["Conf."].rstrip("%"))/100,mkt=r["City"]+r["Event date"],t=r["Bought (UTC)"]))
def ols(x,y,g):
    n=len(x);xb=sum(x)/n;yb=sum(y)/n;sxx=sum((a-xb)**2 for a in x)
    b=sum((a-xb)*(c-yb) for a,c in zip(x,y))/sxx;a0=yb-b*xb;cl=defaultdict(float)
    for xi,yi,gi in zip(x,y,g): cl[gi]+=(xi-xb)*(yi-a0-b*xi)
    G=len(cl);se=math.sqrt(sum(v*v for v in cl.values())/sxx**2*G/(G-1)*(n-1)/(n-2));return b,se,b/se
gap=[s['conf']-s['mid'] for s in S]; mid=[s['mid'] for s in S]
mx=sum(mid)/len(mid); gx=sum(gap)/len(gap)
r=sum((a-mx)*(b-gx) for a,b in zip(mid,gap))/math.sqrt(sum((a-mx)**2 for a in mid)*sum((b-gx)**2 for b in gap))
print("corr(mid,gap)",round(r,3))
y=[s['won']-s['mid'] for s in S]; g=[s['mkt'] for s in S]
print("(won-mid) on conf: b=%.2f se=%.2f t=%.2f"%ols([s['conf'] for s in S],y,g))
print("(won-mid) on mid : b=%.2f se=%.2f t=%.2f"%ols(mid,y,g))
print("time split pnl", T.time_split([s['won']-s['mid'] for s in S],[s['t'] for s in S]))
print("exp max |t| 14 slices", round(T.expected_max_abs_t(14),2))
# Q1
for p in (0.87,0.86,0.79,0.745): print("lose p",p,round(1-p,3))
print("both lose @paid", round(0.13*0.21,4), "@mid", round(0.14*0.255,4), "@bot", round(0.05*0.04,4), "@RT95-96 (0.767)", round(0.233**2,4))
print("LR market/bot", round(0.13*0.21/(0.05*0.04),1))
# Q3
for price,edge in ((0.777,0.0174),(0.777,0.0287),(0.754,0.056),(0.777,0.03),(0.777,0.05)):
    print("bets_needed price",price,"edge",edge, T.bets_needed_for_edge(price,edge), "two-sided", T.bets_needed_for_edge(price,edge,two_sided=True))
print("sd@0.777", round(T.contract_sd(0.777),3), "SE of live 58:", round(T.contract_sd(0.754)/math.sqrt(58)*100,1),"c")
print("EV Mexico mid .86 ask .87", round(T.ev_per_share(0.86,0.87)*100,1),"c; Wuhan mid .745 ask .79", round(T.ev_per_share(0.745,0.79)*100,1),"c roi",round(T.roi(0.745,0.79)*100,1))
print("break-even 87:",T.break_even_rate(0.87),"79:",T.break_even_rate(0.79))
print("kelly q=.767 p=.87", round(T.kelly_binary(0.767,0.87),3), "q=.86 p=.87", round(T.kelly_binary(0.86,0.87),3))
