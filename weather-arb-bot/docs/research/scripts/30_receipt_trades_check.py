"""Could a 30-second poller have caught stale prices after a METAR's receipt? (R-2026-11-29g)

The Challenger's free kill-test for idea E. For every US bucket that a routine
METAR killed in November (the routine max passed its top; 0/6,502 such buckets
won), take the report's aviationweather receiptTime R and every trade in that
bucket's market (data-api v2 trades, second timestamps). A trade at an implied
YES price ≥ 5¢ after R is a stale price someone transacted at — the taker made
(price) per share for certain. Count them by delay after receipt: 0–15 s, 15–30 s,
30–60 s, 1–2 min, 2–5 min.

If almost nothing trades ≥5¢ more than ~15 s after receipt, a 30 s poller cannot
win and the paper test is not worth building. Windows before the receipt show
whether the market reprices before aviationweather has the report (a faster feed).

    python -I 30_receipt_trades_check.py <DATA>
"""
import json
import os
import re
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

S = sys.argv[1]
US = {"atlanta": ("KATL", "America/New_York"), "austin": ("KAUS", "America/Chicago"),
      "chicago": ("KORD", "America/Chicago"), "dallas": ("KDAL", "America/Chicago"),
      "denver": ("KDEN", "America/Denver"), "houston": ("KHOU", "America/Chicago"),
      "los-angeles": ("KLAX", "America/Los_Angeles"), "miami": ("KMIA", "America/New_York"),
      "nyc": ("KLGA", "America/New_York"), "san-francisco": ("KSFO", "America/Los_Angeles"),
      "seattle": ("KSEA", "America/Los_Angeles")}
T_GROUP = re.compile(r"\sT([01])(\d{3})[01]\d{3}\b")
WINDOWS = ((-600, -300), (-300, -120), (-120, -60), (-60, -30), (-30, 0), (0, 15), (15, 30), (30, 60), (60, 120), (120, 300))


def whole_f(c):
    import math
    return math.floor(c * 9 / 5 + 32 + 0.5 + 1e-9)


def temp_c(raw):
    m = T_GROUP.search(raw)
    if m:
        return (-1 if m.group(1) == "1" else 1) * int(m.group(2)) / 10
    m = re.search(r"\s(M?\d{2})/(M?\d{2})?(?=\s)", " " + raw.split(" RMK")[0] + " ")
    if m:
        v = m.group(1)
        return -int(v[1:]) if v.startswith("M") else int(v)
    return None


def bucket_range(label):
    r = re.match(r"\s*(-?\d+)\s*-\s*(-?\d+)", label)
    if r:
        return int(r.group(1)), int(r.group(2))
    n = [int(x) for x in re.findall(r"-?\d+", label)]
    if "higher" in label or "above" in label:
        return n[0], 10 ** 6
    if "below" in label or "lower" in label:
        return -10 ** 6, n[0]
    return n[0], n[0]


def main():
    os.makedirs(os.path.join(S, "metar_rcpt"), exist_ok=True)
    os.makedirs(os.path.join(S, "trades_rcpt"), exist_ok=True)
    events = []
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=60) as cl:
        for city, (icao, zone) in US.items():
            path = os.path.join(S, "metar_rcpt", f"{icao}.json")
            if not os.path.exists(path):
                recs = {}
                start = datetime(2026, 11, 1, tzinfo=timezone.utc)
                for k in range(0, 28, 4):
                    end = start + timedelta(days=k + 4)
                    r = cl.get("https://aviationweather.gov/api/data/metar",
                               params={"ids": icao, "format": "json", "date": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                       "hours": 96})
                    for x in (r.json() if r.status_code == 200 and r.text.startswith("[") else []):
                        recs[(x["obsTime"], x["rawOb"])] = {k2: x.get(k2) for k2 in
                                                            ("obsTime", "receiptTime", "metarType", "rawOb")}
                json.dump(sorted(recs.values(), key=lambda x: x["obsTime"]), open(path, "w"))
            reps = json.load(open(path))
            tz = ZoneInfo(zone)
            for day in range(2, 27):
                d = datetime(2026, 11, day, tzinfo=tz)
                slug = f"highest-temperature-in-{city}-on-november-{day}-2026"
                evs = cl.get("https://gamma-api.polymarket.com/events", params={"slug": slug}).json()
                if not evs:
                    continue
                buckets = []
                for m in evs[0]["markets"]:
                    toks = json.loads(m["clobTokenIds"])
                    outs = [o.lower() for o in json.loads(m["outcomes"])]
                    pr = json.loads(m["outcomePrices"])
                    yi = outs.index("yes")
                    buckets.append(dict(label=m["groupItemTitle"], range=bucket_range(m["groupItemTitle"]),
                                        cid=m["conditionId"], yes=toks[yi], no=toks[1 - yi],
                                        won=float(pr[yi]) >= 0.99))
                routine = []
                for x in reps:
                    raw = x.get("rawOb") or ""
                    if raw.startswith("SPECI") or x.get("metarType") == "SPECI":
                        continue
                    if not d.timestamp() <= x["obsTime"] < d.timestamp() + 86400:
                        continue
                    c = temp_c(raw)
                    if c is not None and x.get("receiptTime"):
                        routine.append((x["obsTime"], whole_f(c),
                                        datetime.fromisoformat(x["receiptTime"].replace("Z", "+00:00")).timestamp()))
                prev = -999
                for ot, v, rcpt in sorted(routine):
                    if v > prev:
                        for b in buckets:
                            lo, hi = b["range"]
                            if hi < 10 ** 6 and prev <= hi < v:
                                events.append(dict(city=city, day=day, label=b["label"], cid=b["cid"], yes=b["yes"],
                                                   no=b["no"], won=b["won"], receipt=rcpt, obs=ot,
                                                   lag_obs_receipt=rcpt - ot))
                        prev = v
                time.sleep(0.05)
        print(f"{len(events)} US dead-bucket events (2–26 Nov); bucket won in {sum(e['won'] for e in events)}")
        cache = {}
        for e in events:
            if e["cid"] not in cache:
                p = os.path.join(S, "trades_rcpt", e["cid"][:18] + ".json")
                if os.path.exists(p):
                    cache[e["cid"]] = json.load(open(p))
                else:
                    r = cl.get("https://data-api.polymarket.com/v2/trades", params={"condition_id": e["cid"], "limit": 1000})
                    rows = r.json().get("data", []) if r.status_code == 200 else []
                    cache[e["cid"]] = rows
                    json.dump(rows, open(p, "w"))
                    time.sleep(0.05)
    agg = {w: [0, 0.0, 0.0, set()] for w in WINDOWS}     # trades, shares, $ captured, events
    wallets = defaultdict(float)
    lagged = []
    for i, e in enumerate(events):
        for t in cache.get(e["cid"], []):
            dt = t["timestamp"] - e["receipt"]
            if not -600 <= dt < 300:
                continue
            yes_px = t["price"] if t["token_id"] == e["yes"] else 1 - t["price"]
            if yes_px < 0.05:
                continue
            for w in WINDOWS:
                if w[0] <= dt < w[1]:
                    agg[w][0] += 1
                    agg[w][1] += t["size"]
                    agg[w][2] += t["size"] * yes_px
                    agg[w][3].add(i)
            wallets[t.get("proxy_wallet", "?")[:10]] += t["size"] * yes_px
        lagged.append(e["lag_obs_receipt"])
    lagged.sort()
    print(f"observation → receipt: median {lagged[len(lagged) // 2] / 60:.1f} min")
    print("trades at an implied YES ≥ 5¢ around the receipt of the report that killed the bucket (negative = before):")
    for w in WINDOWS:
        n, sh, usd, ev = agg[w]
        print(f"  {w[0]:>4}…{w[1]:<4} s vs receipt: {n:4} trades, {sh:9.0f} shares, ${usd:8.0f} of certain profit "
              f"taken, on {len(ev)} events")
    print("who took it (top 5 by $):", sorted(wallets.items(), key=lambda x: -x[1])[:5])
    full = sum(1 for rows in cache.values() if len(rows) >= 1000)
    print(f"markets whose trade list hit the 1,000 cap (older trades missing): {full} of {len(cache)}")


if __name__ == "__main__":
    main()
