"""Idea D, maker version: resting NO bid on buckets above the routine running max at the city's peak hour.

PRE-REGISTERED RULE (fixed before any result was looked at):
  Signal  = bs4.py cell "peak+0h": t = local midnight + PK[city] h (PK = median local hour of the daily routine-METAR max,
            2-26 Nov); v = max routine METAR (SPECI excluded, whole unit) with obsTime + 5 min <= t; every bucket with lo > v
            whose 1-min YES mid p(t) (last print <= 60 min old) is in [0.05, 0.50].
  Order   = NO bid at 1 - A, A = YES ask of the nearest shadow snapshot of that bucket within +-45 min of t;
            if none, A = p + hs, hs = median (ask-bid)/2 of the matched signal rows.
  Fill    = max 1-min YES mid over (t, t+W] >= A + 0.005 (Trader's rule: someone lifts YES there). W = 60 min primary, 30 min.
  Score   = filled orders only, per share P&L = (1 - won) - (1 - A) = A - won, maker fee 0. Cluster = city-day (date also shown).
  Halves  = event day 2-13 Nov / 14-26 Nov. Pass bar: >= +1c per fill in BOTH halves.
  Sensitivity (reported, not used to pick): drop rows where the shadow ask is below p (stale quote).
Run:  botvenv/bin/python -I maker_peak.py <SCRATCHPAD>   (needs ph/, metar_nov/, shadow_in/shadow.csv, pm/trader_maker.pkl)
"""
import json, os, sys
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
S = sys.argv[1]
sys.path.insert(0, "/home/user/TheBossBot-W/weather-arb-bot/docs/research/scripts")
sys.path.insert(0, "/home/user/TheBossBot-W/weather-arb-bot/docs/team/mispar")
from importlib import import_module
m16 = import_module("16_speci_settlement_check")
CITY, temp_c, whole, parse_bucket = m16.CITY, m16.temp_c, m16.whole, m16.parse_bucket
import stats_toolkit as tk
meta = json.load(open(os.path.join(S, "ph", "ph_meta.json")))
z = np.load(os.path.join(S, "ph", "ph_series.npz"))
markets = defaultdict(dict)
for m in meta:
    if m["city"] in CITY:
        markets[(m["city"], m["day"])][m["bucket"]] = (parse_bucket(m["bucket"]), m["token"], m["yes_won"])
def series(tok):
    k = f"t_{tok}"
    return (z[k], z[f"p_{tok}"]) if k in z.files else (None, None)
def price(tok, t):
    tt, pp = series(tok)
    if tt is None: return None
    i = np.searchsorted(tt, t, side="right") - 1
    return None if i < 0 or t - tt[i] > 3600 else float(pp[i])
def wmax(tok, t, w):
    tt, pp = series(tok); sel = pp[(tt > t) & (tt <= t + w)]
    return float(sel.max()) if len(sel) else -1.0
# shadow quotes keyed by (slug, day, bucket)
sh = pd.read_csv(os.path.join(S, "shadow_in", "shadow.csv"), usecols=["taken_at", "city", "event_date", "bucket", "bid", "ask", "market_id"])
slug = lambda c: {"new york": "nyc"}.get(c.lower(), c.lower().replace("ã", "a").replace(" ", "-"))
sh["slug"] = sh.city.map(slug); sh["ts"] = ((pd.to_datetime(sh.taken_at, utc=True) - pd.Timestamp(0, tz="UTC")) // pd.Timedelta("1s")).astype("int64")
Q = {k: (g.ts.values, g.bid.values, g.ask.values) for k, g in sh.groupby(["slug", "event_date", "bucket"])}
# check the fill rule against the Trader's pickle (same rule, his rows)
tm = pd.read_pickle(os.path.join(S, "pm", "trader_maker.pkl"))
mm = tm.merge(sh, left_on=["mk", "ts", "bid", "ask"], right_on=["market_id", "ts", "bid", "ask"])
ok = [(wmax(markets[(r.slug, r.event_date)][r.bucket][1], r.ts, 3600) >= r.ask + 0.005 - 1e-9) == r.fillN
      for r in mm.head(3000).itertuples() if r.bucket in markets.get((r.slug, r.event_date), {})]
print(f"fill-rule check vs trader_maker.pkl: {np.mean(ok)*100:.2f}% agree on {len(ok)} rows")
reports, rowsby, peakh = {}, {}, defaultdict(list)
for (city, day), bk in markets.items():
    icao, zone, unit = CITY[city]; tz = ZoneInfo(zone)
    if icao not in reports: reports[icao] = json.load(open(os.path.join(S, "metar_nov", f"{icao}.json")))
    rows = []
    for r in reports[icao]:
        raw = r.get("rawOb") or ""
        if raw.startswith("SPECI") or r.get("metarType") == "SPECI": continue
        lt = datetime.fromtimestamp(r["obsTime"], timezone.utc).astimezone(tz)
        if lt.date().isoformat() != day: continue
        c, _ = temp_c(raw)
        if c is not None: rows.append((r["obsTime"], whole(c, unit), lt.hour))
    if rows:
        rows.sort(); rowsby[(city, day)] = rows
        mx = max(v for _, v, _ in rows); peakh[city].append(min(h for _, v, h in rows if v == mx))
PK = {c: int(np.median(v)) for c, v in peakh.items()}
sig = []
for (city, day), rows in rowsby.items():
    tz = ZoneInfo(CITY[city][1]); t = (datetime.fromisoformat(day).replace(tzinfo=tz) + timedelta(hours=PK[city])).timestamp()
    seen = [v for ts, v, _ in rows if ts + 300 <= t]
    if not seen: continue
    v = max(seen)
    for b, ((lo, hi), tok, won) in markets[(city, day)].items():
        if lo <= v: continue
        p = price(tok, t)
        if p is None or not 0.05 <= p <= 0.50: continue
        A = None
        if (city, day, b) in Q:
            qt, qb, qa = Q[(city, day, b)]; i = int(np.argmin(np.abs(qt - t)))
            if abs(qt[i] - t) <= 2700 and qa[i] > qb[i]: A, hsq = float(qa[i]), (qa[i] - qb[i]) / 2
        sig.append(dict(city=city, day=day, tok=tok, won=int(won), p=p, t=t, A=A, hs=hsq if A else None))
d = pd.DataFrame(sig); hs = float(d.hs.dropna().median()); d["src"] = d.A.notna(); d["A"] = d.A.fillna(d.p + hs)
d["cd"] = d.city + "|" + d.day; d["h1"] = d.day <= "2026-11-13"
print(f"signals {len(d)} (city-days {d.cd.nunique()}, dates {d.day.nunique()}), shadow quote {d.src.sum()}, fallback hs {100*hs:.2f}c, "
      f"mean A-p {100*(d.A-d.p).mean():+.2f}c, stale (A<p) {(d.A < d.p).sum()}, taker-at-mid check {100*((1-d.won)-(1-d.p)).mean():+.2f}c")
def rep(x, tag):
    r = tk.clustered_mean(x.pnl, x.cd); rd = tk.clustered_mean(x.pnl, x.day)
    return (f"{tag}: fills {r['n']} ({r['clusters']} city-days) {100*r['mean']:+.2f}c CI [{100*r['ci95'][0]:+.2f},{100*r['ci95'][1]:+.2f}] "
            f"t {r['t']:+.2f} | by date t {rd['t']:+.2f} | NO won {100*(1-x.won.mean()):.1f}% at NO {100*(1-x.A.mean()):.1f}c")
for W in (3600, 1800):
    d["fill"] = [wmax(r.tok, r.t, W) >= r.A + 0.005 - 1e-9 for r in d.itertuples()]
    print(f"\n=== W {W//60} min ===")
    for lab, msk in (("YES won (NO loses)", d.won == 1), ("YES lost (NO wins)", d.won == 0)):
        k, n = int(d.fill[msk].sum()), int(msk.sum()); lo, hi = tk.wilson_ci(k, n)
        print(f" fill rate | {lab}: {k}/{n} = {100*k/n:.1f}% [{100*lo:.1f},{100*hi:.1f}]")
    f = d[d.fill].assign(pnl=lambda x: x.A - x.won)
    for tag, x in (("ALL", f), ("H1 2-13", f[f.h1]), ("H2 14-26", f[~f.h1]), ("ALL no-stale", f[f.A >= f.p]), ("ALL shadow-only", f[f.src])):
        print(" " + rep(x, tag))
    po = d.assign(pnl=np.where(d.fill, d.A - d.won, 0.0)); r = tk.clustered_mean(po.pnl, po.cd)
    print(f" per order posted: {100*r['mean']:+.2f}c t {r['t']:+.2f}")
