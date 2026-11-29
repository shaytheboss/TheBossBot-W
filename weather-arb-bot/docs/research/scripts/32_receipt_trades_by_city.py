"""Idea E outside the US: do the slow-to-publish cities leave stale prices after receipt? (R-2026-11-29i)

`30_` found no stale trades after aviationweather's receipt in the US, where a
report reaches aviationweather ~3.5 min after its observation. A two-hour log
(29 Nov) showed the same receipt delay is much longer elsewhere — Mexico City
~15 min, Kuala Lumpur ~8, Tokyo 5–9, Toronto ~7, London and Ankara ~5 — and that
IEM's feed is never faster (same NOAA pipe). If the market waits for the public
report, those cities should show trades at dead-bucket prices after receipt.

Same method as `30_`, for every city in `16_`'s table except Hong Kong (HKO
settles it): replay the routine METARs (T-group tenths, rounded half up, local
day) with their aviationweather `receiptTime`; each time the running max passes
a bucket's top that bucket is dead (0 of thousands ever won). Every trade in
that bucket's market at an implied YES ≥ 5¢ is counted by its time relative to
the killing report's receipt R and its observation O. Trades after R are prices
a poller of aviationweather could still have taken; trades between O and R were
taken by someone reading the report (or the trend) before it was public.

Fetches `<DATA>/metar_rcpt/<ICAO>.json` (aviationweather keeps ~4 weeks, so run
it before the start of December) and caches trades in `<DATA>/trades_rcpt/`
(shared with `30_`). Public endpoints only, ~20 minutes the first time.

    python -I 32_receipt_trades_by_city.py <DATA>
"""
import json
import os
import statistics as st
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from importlib import import_module
from zoneinfo import ZoneInfo

import httpx

S = sys.argv[1]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
m16 = import_module("16_speci_settlement_check")
CITY, temp_c, whole, parse_bucket = m16.CITY, m16.temp_c, m16.whole, m16.parse_bucket
AFTER = ((0, 60), (60, 300), (300, 900))         # seconds after receipt
MIN_YES = 0.05


def fetch_reports(cl, icao):
    path = os.path.join(S, "metar_rcpt", f"{icao}.json")
    if os.path.exists(path):
        return json.load(open(path))
    recs = {}
    start = datetime(2026, 11, 1, tzinfo=timezone.utc)
    for k in range(0, 28, 2):                     # 48 h per request: 30-min stations + SPECI stay under the 400 cap
        end = start + timedelta(days=k + 2)
        r = cl.get("https://aviationweather.gov/api/data/metar",
                   params={"ids": icao, "format": "json", "date": end.strftime("%Y-%m-%dT%H:%M:%SZ"), "hours": 48})
        rows = r.json() if r.status_code == 200 and r.text.startswith("[") else []
        if len(rows) >= 400:
            print(f"  warning: {icao} request ending {end:%d %b} hit the 400-record cap")
        for x in rows:
            recs[(x["obsTime"], x["rawOb"])] = {k2: x.get(k2) for k2 in ("obsTime", "receiptTime", "metarType", "rawOb")}
        time.sleep(0.1)
    out = sorted(recs.values(), key=lambda x: x["obsTime"])
    json.dump(out, open(path, "w"))
    return out


def fetch_trades(cl, cid):
    p = os.path.join(S, "trades_rcpt", cid[:18] + ".json")
    if os.path.exists(p):
        return json.load(open(p))
    rows, cursor = [], None
    for _ in range(5):                            # up to 5,000 trades per market
        params = {"condition_id": cid, "limit": 1000}
        if cursor:
            params["cursor"] = cursor
        r = cl.get("https://data-api.polymarket.com/v2/trades", params=params)
        if r.status_code != 200:
            break
        j = r.json()
        rows += j.get("data", [])
        cursor = j.get("next_cursor")
        if len(j.get("data", [])) < 1000 or not cursor:
            break
        time.sleep(0.05)
    json.dump(rows, open(p, "w"))
    time.sleep(0.05)
    return rows


def main():
    os.makedirs(os.path.join(S, "metar_rcpt"), exist_ok=True)
    os.makedirs(os.path.join(S, "trades_rcpt"), exist_ok=True)
    events, lags = [], defaultdict(list)
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"}, timeout=60) as cl:
        for city, (icao, zone, unit) in CITY.items():
            reps = fetch_reports(cl, icao)
            tz = ZoneInfo(zone)
            for day in range(2, 27):
                d = datetime(2026, 11, day, tzinfo=tz)
                evs = cl.get("https://gamma-api.polymarket.com/events",
                             params={"slug": f"highest-temperature-in-{city}-on-november-{day}-2026"}).json()
                if not evs:
                    continue
                buckets = []
                for m in evs[0]["markets"]:
                    toks, pr = json.loads(m["clobTokenIds"]), json.loads(m["outcomePrices"])
                    yi = [o.lower() for o in json.loads(m["outcomes"])].index("yes")
                    buckets.append(dict(label=m["groupItemTitle"], range=parse_bucket(m["groupItemTitle"]),
                                        cid=m["conditionId"], yes=toks[yi], won=float(pr[yi]) >= 0.99))
                routine = []
                for x in reps:
                    raw = x.get("rawOb") or ""
                    if raw.startswith("SPECI") or x.get("metarType") == "SPECI" or not x.get("receiptTime"):
                        continue
                    if not d.timestamp() <= x["obsTime"] < d.timestamp() + 86400:
                        continue
                    c, _ = temp_c(raw)
                    if c is not None:
                        rcpt = datetime.fromisoformat(x["receiptTime"].replace(" ", "T").replace("Z", "")
                                                      ).replace(tzinfo=timezone.utc).timestamp()
                        routine.append((x["obsTime"], whole(c, unit), rcpt))
                        lags[city].append(rcpt - x["obsTime"])
                prev = -999                                # as in `30_`: the day's first report counts too
                for ot, v, rcpt in sorted(routine):
                    if v <= prev:
                        continue
                    for b in buckets:
                        lo, hi = b["range"]
                        if hi < 10 ** 6 and prev <= hi < v:
                            events.append(dict(city=city, day=day, label=b["label"], cid=b["cid"], yes=b["yes"],
                                               won=b["won"], obs=ot, receipt=rcpt))
                    prev = v
                time.sleep(0.05)
            print(f"{city}: {sum(e['city'] == city for e in events)} dead-bucket events so far", flush=True)
        trades = {e["cid"]: None for e in events}
        for i, cid in enumerate(trades):
            trades[cid] = fetch_trades(cl, cid)
            if i % 500 == 0:
                print(f"  trades {i}/{len(trades)}", flush=True)

    print(f"\n{len(events)} dead-bucket events, 2–26 Nov, {len({e['city'] for e in events})} cities; "
          f"dead bucket won: {sum(e['won'] for e in events)}")
    capped = sum(1 for rows in trades.values() if len(rows) >= 5000)
    print(f"markets whose trade list hit the 5,000 cap: {capped} of {len(trades)}")
    per = defaultdict(lambda: dict(n=0, pre=[0, 0.0], obs_r=[0, 0.0], **{f"a{w[0]}": [0, 0.0] for w in AFTER}))
    wallets = defaultdict(float)
    for e in events:
        c = per[e["city"]]
        c["n"] += 1
        for t in trades.get(e["cid"]) or []:
            yes_px = t["price"] if t["token_id"] == e["yes"] else 1 - t["price"]
            if yes_px < MIN_YES:
                continue
            usd = t["size"] * yes_px
            ts = t["timestamp"]
            if e["obs"] - 900 <= ts < e["obs"]:
                key = "pre"
            elif e["obs"] <= ts < e["receipt"]:
                key = "obs_r"
            else:
                dt = ts - e["receipt"]
                key = next((f"a{w[0]}" for w in AFTER if w[0] <= dt < w[1]), None)
                if key:
                    wallets[t.get("proxy_wallet", "?")[:10]] += usd
            if key:
                c[key][0] += 1
                c[key][1] += usd
    cols = ["pre", "obs_r"] + [f"a{w[0]}" for w in AFTER]
    print("\ntrades at implied YES ≥ 5¢ on buckets the report killed — count / $ taken")
    print(f"{'city':14} {'lag':>5} {'ev':>4} | {'15m before O':>14} {'O → R':>14} | "
          + " ".join(f"{f'R+{w[0]}–{w[1]}s':>14}" for w in AFTER))
    rows = sorted(per.items(), key=lambda kv: -st.median(lags[kv[0]]) if lags[kv[0]] else 0)
    tot = {k: [0, 0.0] for k in cols}
    for city, c in rows:
        lag = st.median(lags[city]) / 60 if lags[city] else float("nan")
        for k in cols:
            tot[k][0] += c[k][0]
            tot[k][1] += c[k][1]
        print(f"{city:14} {lag:5.1f} {c['n']:4} | " + " ".join(f"{c[k][0]:5} ${c[k][1]:7.0f}" for k in cols))
    print(f"{'all':14} {'':5} {sum(c['n'] for c in per.values()):4} | "
          + " ".join(f"{tot[k][0]:5} ${tot[k][1]:7.0f}" for k in cols))
    print("after-receipt takers (top 5 by $):", sorted(wallets.items(), key=lambda x: -x[1])[:5])


if __name__ == "__main__":
    main()
