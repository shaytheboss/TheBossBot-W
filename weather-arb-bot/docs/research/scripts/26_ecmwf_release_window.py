"""How much of an ECMWF-release move is left for a slow (manual) trader? (R-2026-11-29f)

The most profitable wallet buys within ~1 minute of each ECMWF release, in bursts
starting about 07:20, 13:30, 19:40 and 01:20 UTC, mostly for the NEXT day's market
(R-2026-11-27g). For every closed temperature market of 2–26 Nov, this fetches the
1-minute YES mids of every bucket over the local day BEFORE the event (stored in
<DATA>/ph_prev/), then, at each release time R (the burst start):

  move  Δ = mid(R + 3 min) − mid(R − 5 min)
  rule  (pre-registered) |Δ| ≥ 3¢ → buy in the direction of the move (YES if up,
        NO if down) at the mid at R + k, k = 1, 5, 10, 30, 60 min; hold to
        settlement; subtract a half-spread (2¢).
  check the same rule at placebo times R + 3 h (no release); both halves
        (events 2–13 / 14–26 Nov); t clustered by market.

    python -I 26_ecmwf_release_window.py <DATA>
"""
import asyncio
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import numpy as np

S = sys.argv[1]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "team", "mispar"))
from stats_toolkit import clustered_mean  # noqa: E402

TZ = {}
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "04_fetch_minute_prices.py")).read()
     .split("evs = {}")[0].split("S = sys.argv[1]")[1])           # reuse 04_'s TZ table
RELEASES = ((7, 20), (13, 30), (19, 40), (1, 20))                  # UTC burst starts (R-2026-11-27g)
LAGS = (1, 5, 10, 30, 60)
HALF = 0.02
MIN_MOVE = 0.03


async def fetch_prev(meta):
    out_path = os.path.join(S, "ph_prev", "series.json")
    if os.path.exists(out_path):
        return json.load(open(out_path))
    os.makedirs(os.path.join(S, "ph_prev"), exist_ok=True)
    out, sem = {}, asyncio.Semaphore(8)

    async def one(client, m):
        tz = ZoneInfo(TZ[m["city"]])
        d = datetime.fromisoformat(m["day"])
        start = datetime(d.year, d.month, d.day, tzinfo=tz) - timedelta(days=1)
        async with sem:
            for attempt in range(5):
                try:
                    r = await client.get("https://clob.polymarket.com/prices-history",
                                         params={"market": m["token"], "startTs": int(start.timestamp()),
                                                 "endTs": int((start + timedelta(days=1)).timestamp()), "fidelity": 1})
                    if r.status_code == 429 or r.status_code >= 500:
                        await asyncio.sleep(2 ** attempt)
                        continue
                    h = r.json().get("history", []) if r.status_code == 200 else []
                    out[m["token"]] = [[x["t"], x["p"]] for x in h]
                    return
                except Exception:  # noqa: BLE001
                    await asyncio.sleep(2 ** attempt)

    async with httpx.AsyncClient(headers={"User-Agent": "Mozilla/5.0"}, timeout=40) as client:
        await asyncio.gather(*(one(client, m) for m in meta))
    json.dump(out, open(out_path, "w"))
    return out


def main():
    meta = json.load(open(os.path.join(S, "ph", "ph_meta.json")))
    meta = [m for m in meta if m["city"] in TZ]
    series = asyncio.run(fetch_prev(meta))
    print(f"day-before series: {sum(1 for v in series.values() if v)} of {len(meta)} buckets")
    events = defaultdict(list)                     # (kind, lag) → [(pnl, market, half)]
    for m in meta:
        h = series.get(m["token"]) or []
        if len(h) < 60:
            continue
        tt = np.array([x[0] for x in h])
        pp = np.array([x[1] for x in h], dtype=float)

        def mid(t):
            i = np.searchsorted(tt, t, side="right") - 1
            return None if i < 0 else float(pp[i])
        won = 1.0 if m["yes_won"] else 0.0
        half = "2-13" if m["day"] <= "2026-11-13" else "14-26"
        t0, t1 = int(tt[0]), int(tt[-1])
        day = datetime.fromtimestamp(t0, timezone.utc).date()
        for dd in (day, day + timedelta(days=1)):
            for hh, mm in RELEASES:
                r = datetime(dd.year, dd.month, dd.day, hh, mm, tzinfo=timezone.utc).timestamp()
                for kind, base in (("release", r), ("placebo +3h", r + 3 * 3600)):
                    if not (t0 + 600 <= base <= t1 - 3600):
                        continue
                    a, b = mid(base - 300), mid(base + 180)
                    if a is None or b is None or abs(b - a) < MIN_MOVE:
                        continue
                    up = b > a
                    for lag in LAGS:
                        p = mid(base + 60 * lag)
                        if p is None:
                            continue
                        pnl = (won - p if up else p - won) - HALF
                        events[(kind, lag)].append((pnl, m["slug"], half, b - a))
    for kind in ("release", "placebo +3h"):
        print(f"\n{kind}: moves of ≥{100 * MIN_MOVE:.0f}¢ in the 8 minutes around the time")
        for lag in LAGS:
            ev = events[(kind, lag)]
            if not ev:
                continue
            r = clustered_mean([e[0] for e in ev], [e[1] for e in ev])
            halves = {h: clustered_mean([e[0] for e in ev if e[2] == h], [e[1] for e in ev if e[2] == h])
                      for h in ("2-13", "14-26")}
            print(f"  follow at +{lag:>2} min: n {r['n']} ({r['clusters']} markets) "
                  f"{100 * r['mean']:+.2f}¢/share after a 2¢ half-spread (t {r['t']:.2f}); halves "
                  + ", ".join(f"{h} {100 * v['mean']:+.2f}¢ (t {v['t']:.2f})" for h, v in halves.items()))
    json.dump({f"{k[0]}|{k[1]}": v for k, v in events.items()}, open(os.path.join(S, "ph_prev", "events.json"), "w"))


if __name__ == "__main__":
    main()
