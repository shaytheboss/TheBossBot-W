import csv, json, os, sys, statistics as st
from collections import defaultdict, Counter
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import numpy as np
S = "/tmp/claude-0/-home-user/9b4bf116-bc34-592f-b997-7d09bb363057/scratchpad"
sys.argv = ["x", S]
sys.path.insert(0, "/home/user/TheBossBot-W/weather-arb-bot/docs/research/scripts")
from importlib import import_module
m16 = import_module("16_speci_settlement_check")
CITY, temp_c, whole, parse_bucket = m16.CITY, m16.temp_c, m16.whole, m16.parse_bucket
US = {c: v for c, v in CITY.items() if v[2] == "F"}
def sensor(icao):
    out = {}
    for r in csv.DictReader(open(f"{S}/asos1min/{icao}.csv")):
        try: out[int(datetime.strptime(r["valid(UTC)"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp())] = float(r["tmpf"])
        except Exception: pass
    return out
# 1. alignment incl. +-60
print("ALIGNMENT mean|1min - METAR F| by lag (min):")
for icao in ("KORD", "KDEN", "KSEA"):
    sen = sensor(icao)
    reps = [x for x in json.load(open(f"{S}/metar_rcpt/{icao}.json")) if not x["rawOb"].startswith("SPECI")]
    res = []
    for lag in (-60, -30, -5, -2, -1, 0, 1, 2, 5, 30, 60):
        d = []
        for x in reps:
            c, _ = temp_c(x["rawOb"])
            if c is None: continue
            t = x["obsTime"] - x["obsTime"] % 60 + lag * 60
            if t in sen: d.append(abs(sen[t] - (c * 9 / 5 + 32)))
        res.append((lag, round(st.mean(d), 2), len(d)))
    print(" ", icao, res)
# 2-5
meta = json.load(open(f"{S}/ph/ph_meta.json")); z = np.load(f"{S}/ph/ph_series.npz")
markets = defaultdict(dict)
for m in meta:
    if m["city"] in US: markets[(m["city"], m["day"])][m["bucket"]] = (parse_bucket(m["bucket"]), m["token"])
def ser(tok):
    k = f"t_{tok}"
    return (z[k], z[f"p_{tok}"]) if k in z.files else (None, None)
def mid(tok, t):
    tt, pp = ser(tok)
    if tt is None: return None
    i = np.searchsorted(tt, t, side="right") - 1
    return None if i < 0 else float(pp[i])
def age(tok, t):   # minutes since the mid last changed, as of t
    tt, pp = ser(tok)
    i = np.searchsorted(tt, t, side="right") - 1
    if i < 0: return None
    j = i
    while j > 0 and pp[j - 1] == pp[i]: j -= 1
    return (t - tt[j]) / 60, (t - tt[i]) / 60
ev = []
for (city, day), bk in sorted(markets.items()):
    icao, zone, unit = US[city]; tz = ZoneInfo(zone)
    reps = json.load(open(f"{S}/metar_rcpt/{icao}.json")); sen = sensor(icao)
    rows, speci = [], []
    for x in reps:
        raw = x.get("rawOb") or ""
        if datetime.fromtimestamp(x["obsTime"], timezone.utc).astimezone(tz).date().isoformat() != day: continue
        c, _ = temp_c(raw)
        if c is None: continue
        (speci if raw.startswith("SPECI") or x.get("metarType") == "SPECI" else rows).append((x["obsTime"], whole(c, unit)))
    rows.sort()
    if not rows: continue
    day_max = max(v for _, v in rows)
    t0 = datetime.fromisoformat(day).replace(tzinfo=tz).timestamp()
    for b, ((lo, hi), tok) in bk.items():
        if hi >= 10 ** 6: continue
        first = None
        for t in range(int(t0) + 6 * 3600, int(t0) + 86400, 60):
            if sen.get(t, -999) > hi + 1:
                rm = max((v for ot, v in rows if ot <= t), default=-999)
                if rm > hi: break
                p1 = mid(tok, t + 60)
                if first is None: first = (t, p1)
                if p1 is not None and p1 >= 0.02:
                    sp = max((v for ot, v in speci if ot + 180 <= t), default=-999)
                    ev.append(dict(city=city, day=day, b=b, t=t, p1=p1, dead=day_max > hi, win=lo <= day_max <= hi,
                                   is_first=(first[0] == t), p_first=first[1], age=age(tok, t + 60), speci_above=sp > hi,
                                   pm5=mid(tok, t - 300)))
                    break
print(f"\nREPLICA margin 1: n={len(ev)} dead={np.mean([e['dead'] for e in ev]):.3f} edge {100*np.mean([e['dead']-(1-e['p1']) for e in ev]):+.1f}c")
nf = [e for e in ev if not e["is_first"]]
print(f"  not the first sensor crossing (earlier one had YES<2c): {len(nf)}; edge {100*np.mean([e['dead']-(1-e['p1']) for e in nf]):+.1f}c" if nf else "  all first")
f = [e for e in ev if e["is_first"]]
print(f"  first crossings only: {len(f)}; edge {100*np.mean([e['dead']-(1-e['p1']) for e in f]):+.1f}c")
print(f"  a public SPECI already above the top: {sum(e['speci_above'] for e in ev)}")
ages = [e["age"][0] for e in ev if e["age"]]; gaps = [e["age"][1] for e in ev if e["age"]]
print(f"  mid unchanged for (min) at +1: median {st.median(ages):.0f}, >=30 min in {sum(a>=30 for a in ages)}; last history point age median {st.median(gaps):.1f}")
stale = [e for e in ev if e["age"] and e["age"][0] >= 30]
if stale: print(f"  stale-mid (unchanged >=30 min) subset: n={len(stale)} edge {100*np.mean([e['dead']-(1-e['p1']) for e in stale]):+.1f}c; fresh: {100*np.mean([e['dead']-(1-e['p1']) for e in ev if e not in stale]):+.1f}c")
surv = [e for e in ev if not e["dead"]]
print(f"  survivors {len(surv)}: bucket won {sum(e['win'] for e in surv)}; mean NO loss {100*np.mean([1-e['p1'] for e in surv if e['win']]):.0f}c")
pnl = [(1 if not e["win"] else 0) - (1 - e["p1"]) for e in ev]
print(f"  P&L counting NO wins below the bucket too: {100*np.mean(pnl):+.1f}c; worst city-day: {min(sum(((1 if not e['win'] else 0)-(1-e['p1'])) for e in ev if (e['city'],e['day'])==k) for k in {(e['city'],e['day']) for e in ev}):+.2f}$/share-set")
print(f"  YES mid 5 min BEFORE the crossing vs +1: mean {np.mean([e['pm5'] for e in ev if e['pm5'] is not None]):.3f} vs {np.mean([e['p1'] for e in ev]):.3f}")
ov = [e for e in ev if "2026-11-22" <= e["day"] <= "2026-11-26"]
print(f"\nOVERLAP with 25_ (22-26 Nov): {len(ov)} crossings with YES>=2c; YES>=5c: {sum(e['p1']>=0.05 for e in ov)}; >=10c: {sum(e['p1']>=0.10 for e in ov)}; edge {100*np.mean([e['dead']-(1-e['p1']) for e in ov]):+.1f}c")
pc = json.load(open(f"{S}/precall_calls.json"))
pc = [c for c in pc if c["margin"] == 1 and c["confirm"] == 1 and c["day"] <= "2026-11-26"]
print(f"  25_ calls (margin 1, 1 reading) on 22-26 Nov: {len(pc)}; YES>=5c at +2: {sum((c['mids'].get('2') or 0)>=0.05 for c in pc)}")
k34 = {(e['city'], e['day'], e['b']) for e in ov}; k25 = {(c['city'], c['day'], c['bucket']) for c in pc}
print(f"  same bucket in both: {len(k34 & k25)}; only 34_: {len(k34 - k25)}; only 25_: {len(k25 - k34)}")
both = [(e, next(c for c in pc if (c['city'],c['day'],c['bucket'])==(e['city'],e['day'],e['b']))) for e in ov if (e['city'],e['day'],e['b']) in k25]
if both:
    lead = [ (datetime.fromisoformat(str(c.get('t'))).timestamp() if c.get('t') else None) for e,c in both]
    print("  for shared buckets: 34_ YES at +1 mean %.3f; 25_ YES at +2 mean %.3f" % (np.mean([e['p1'] for e,c in both]), np.mean([c['mids'].get('2') or 0 for e,c in both])))
print("\nONLY-34 crossings, 22-26 Nov: what the 5-min feed showed")
from datetime import datetime as DT
cnt = Counter()
for e in ov:
    if (e['city'], e['day'], e['b']) in k25: continue
    icao = US[e['city']][0]
    n5 = [(DT.fromisoformat(r['t']).timestamp(), r['c']) for r in json.load(open(f"{S}/nws5/{icao}.json")) if not r['raw'] and r['c'] is not None]
    lo, hi = parse_bucket(e['b'])
    win = [(round((t - e['t'])/60), c, whole(c - 0.5, 'F')) for t, c in n5 if -15*60 <= t - e['t'] <= 45*60]
    callable_ = [w for w in win if hi < w[2] - 1]
    cnt['no 5-min readings in window' if not win else ('5-min would call' if callable_ else '5-min never shows it')] += 1
    if len(cnt) and sum(cnt.values()) <= 6:
        print(f"  {e['city']} {e['day']} {e['b']} t={DT.fromtimestamp(e['t'], timezone.utc):%H:%M} YES {e['p1']:.2f} dead={e['dead']} 5min(min,c,f_lo)={win[:6]}")
print(" ", dict(cnt))
