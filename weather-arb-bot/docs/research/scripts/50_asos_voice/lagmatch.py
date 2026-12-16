import csv, json, re, sys, math, datetime as dt
from collections import defaultdict
SP = sys.argv[1]
st = ["KATL","KAUS","KDAL","KDEN","KHOU","KLAX","KLGA","KMIA","KORD","KSEA","KSFO"]
def rhu(x): return math.floor(x+0.5)
tot = defaultdict(int); n=0
avgm = defaultdict(int)
for s in st:
    one = {}
    for row in csv.DictReader(open(f"{SP}/acft/asos1min/{s}.csv")):
        try: one[dt.datetime.strptime(row["valid(UTC)"], "%Y-%m-%d %H:%M")] = float(row["tmpf"])
        except: pass
    for m in json.load(open(f"{SP}/metar_rcpt/{s}.json")):
        if m.get("metarType")!="METAR": continue
        g = re.search(r" T([01])(\d{3})([01])\d{3}", m["rawOb"])
        if not g: continue
        c = int(g.group(2))/10*(-1 if g.group(1)=="1" else 1)
        F = rhu(c*1.8+32)
        t = dt.datetime.utcfromtimestamp(m["obsTime"])
        if t not in one: continue
        n+=1
        for lag in range(-6,3):
            v = one.get(t+dt.timedelta(minutes=lag))
            if v is not None and v==F: tot[lag]+=1
        for end in range(-3,2):
            vals=[one.get(t+dt.timedelta(minutes=end-k)) for k in range(5)]
            if all(v is not None for v in vals):
                if rhu(sum(vals)/5)==F: avgm[end]+=1
        # voice-c check: whole-C of METAR vs whole-C of 1-min at lags
print("n", n)
for lag in sorted(tot): print("lag", lag, f"{tot[lag]/n:.3f}")
for e in sorted(avgm): print("5min avg ending", e, f"{avgm[e]/n:.3f}")
