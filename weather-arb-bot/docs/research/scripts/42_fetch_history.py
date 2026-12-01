"""Routine METARs and minute market mids for June–October, for the per-city test (R-2026-12-01b).

aviationweather keeps ~4 weeks, so older reports come from IEM's archive
(`asos.py`, report types 3 + 4). IEM files some half-hourly routine reports as
"specials" and has no receipt time, so, per station, from November's
aviationweather data (`<NOV>/metar_rcpt/`, script `32_`):
  * routine  = a report at one of the station's regular minutes (minutes holding
               ≥ 30% of November's days); SPECIs at other minutes are dropped;
  * receipt  = observation + the station's 90th-percentile November delay
               (conservative: a report counts as seen a little late).
The settled outcome is taken from the market itself (the bucket that resolved
YES), not from these reports.

Market mids: every bucket of every `highest-temperature-in-<city>-on-<day>`
event (gamma, by slug), CLOB prices-history at 1-minute fidelity over 09:00–14:00
local only (decision times 10–13).

    python -I 42_fetch_history.py metar  <OUT> <NOV> [first=2026-06-01] [last=2026-10-31]
    python -I 42_fetch_history.py market <OUT> [first=2026-06-01] [last=2026-10-31]

Writes `<OUT>/metar_rcpt/<ICAO>.json` (aviationweather's shape, routine only) and
`<OUT>/ph/ph_series.npz` + `ph_meta.json` (script `04_`'s shape).
"""
import asyncio
import csv
import io
import json
import os
import sys
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from importlib import import_module
from zoneinfo import ZoneInfo

import httpx
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CITY = import_module("16_speci_settlement_check").CITY
IEM = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
UA = {"User-Agent": "research-script"}


def iem_id(icao):
    return icao[1:] if icao.startswith("K") else icao      # IEM files US stations under the 3-letter id


def november_profile(nov, icao):
    """Regular report minutes and the 90th-percentile receipt delay (s), from aviationweather."""
    rows = [x for x in json.load(open(os.path.join(nov, "metar_rcpt", f"{icao}.json")))
            if x.get("receiptTime") and not ((x.get("rawOb") or "").startswith("SPECI") or x.get("metarType") == "SPECI")]
    days = len({datetime.fromtimestamp(x["obsTime"], timezone.utc).date() for x in rows}) or 1
    mins = Counter(datetime.fromtimestamp(x["obsTime"], timezone.utc).minute for x in rows)
    regular = {m for m, n in mins.items() if n >= 0.3 * days}
    delay = sorted(datetime.fromisoformat(x["receiptTime"].replace(" ", "T").replace("Z", "")).replace(
        tzinfo=timezone.utc).timestamp() - x["obsTime"] for x in rows)
    return regular, (delay[int(0.9 * (len(delay) - 1))] if delay else 600.0)


def months(d0, d1):
    d = date(d0.year, d0.month, 1)
    while d <= d1:
        nxt = date(d.year + d.month // 12, d.month % 12 + 1, 1)
        yield max(d, d0), min(nxt, d1 + timedelta(days=1))
        d = nxt


def fetch_metar(out, nov, d0, d1):
    os.makedirs(os.path.join(out, "metar_rcpt"), exist_ok=True)
    with httpx.Client(timeout=120, headers=UA) as cl:
        for city, (icao, _zone, _unit) in sorted(CITY.items()):
            path = os.path.join(out, "metar_rcpt", f"{icao}.json")
            if city == "hong-kong" or os.path.exists(path):
                continue
            regular, delay = november_profile(nov, icao)
            recs = {}
            for a, b in months(d0, d1):
                for attempt in range(5):
                    try:
                        r = cl.get(IEM, params=[("station", iem_id(icao)), ("data", "metar"), ("tz", "Etc/UTC"),
                                                ("format", "onlycomma"), ("latlon", "no"), ("missing", "M"),
                                                ("direct", "no"), ("report_type", "3"), ("report_type", "4"),
                                                ("year1", a.year), ("month1", a.month), ("day1", a.day),
                                                ("year2", b.year), ("month2", b.month), ("day2", b.day)])
                        if r.status_code == 200 and r.text.startswith("station"):
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(10 * (attempt + 1))
                else:
                    raise SystemExit(f"IEM failed for {icao} {a}")
                for row in csv.DictReader(io.StringIO(r.text)):
                    t = datetime.strptime(row["valid"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
                    if t.minute in regular and row["metar"] not in ("", "M"):
                        rc = datetime.fromtimestamp(t.timestamp() + delay, timezone.utc)
                        recs[int(t.timestamp())] = {"obsTime": int(t.timestamp()), "rawOb": "METAR " + row["metar"],
                                                    "receiptTime": rc.strftime("%Y-%m-%d %H:%M:%S"), "metarType": "METAR"}
            json.dump(sorted(recs.values(), key=lambda x: x["obsTime"]), open(path, "w"))
            print(f"  {icao}: {len(recs)} routine reports (minutes {sorted(regular)}, delay p90 {delay / 60:.1f} min)",
                  flush=True)


def fetch_market(out, d0, d1):
    tz = {c: v[1] for c, v in CITY.items()}
    os.makedirs(os.path.join(out, "ph"), exist_ok=True)
    days = [d0 + timedelta(days=i) for i in range((d1 - d0).days + 1)]
    slugs = [(c, d) for c in sorted(CITY) if c != "hong-kong" for d in days]
    sem = asyncio.Semaphore(8)
    series, meta, stats = {}, [], Counter()

    async def get(cl, url, params):
        for attempt in range(6):
            try:
                r = await cl.get(url, params=params)
                if r.status_code == 200:
                    return r.json()
                if r.status_code not in (429,) and r.status_code < 500:
                    return None
            except (httpx.HTTPError, ValueError):
                pass
            await asyncio.sleep(2 ** attempt)
        stats["failed"] += 1
        return None

    async def one(cl, city, day):
        async with sem:
            slug = f"highest-temperature-in-{city}-on-{day.strftime('%B').lower()}-{day.day}-{day.year}"
            ev = await get(cl, "https://gamma-api.polymarket.com/events", {"slug": slug})
            if not ev:
                stats["no event"] += 1
                return
            t0 = datetime(day.year, day.month, day.day, 9, tzinfo=ZoneInfo(tz[city]))
            for m in ev[0].get("markets", []):
                try:
                    toks, outs, prices = (json.loads(m[k]) for k in ("clobTokenIds", "outcomes", "outcomePrices"))
                    yi = [o.lower() for o in outs].index("yes")
                except (KeyError, ValueError, TypeError):
                    continue
                h = await get(cl, "https://clob.polymarket.com/prices-history",
                              {"market": toks[yi], "startTs": int(t0.timestamp()),
                               "endTs": int((t0 + timedelta(hours=5)).timestamp()), "fidelity": 1})
                hist = (h or {}).get("history", [])
                series[toks[yi]] = (np.array([x["t"] for x in hist], dtype=np.int64),
                                    np.array([x["p"] for x in hist], dtype=np.float32))
                meta.append({"slug": slug, "city": city, "day": day.isoformat(), "bucket": m.get("groupItemTitle"),
                             "token": toks[yi], "yes_won": float(prices[yi]) >= 0.99})
                stats["tokens"] += 1
            stats["events"] += 1
            if stats["events"] % 500 == 0:
                print(f"  {stats['events']} events, {stats['tokens']} tokens, {dict(stats)}", time.strftime("%H:%M:%S"),
                      flush=True)

    async def main():
        async with httpx.AsyncClient(headers={"User-Agent": "Mozilla/5.0"}, timeout=40) as cl:
            await asyncio.gather(*(one(cl, c, d) for c, d in slugs))

    asyncio.run(main())
    np.savez_compressed(os.path.join(out, "ph", "ph_series.npz"), **{f"t_{k}": v[0] for k, v in series.items()},
                        **{f"p_{k}": v[1] for k, v in series.items()})
    json.dump(meta, open(os.path.join(out, "ph", "ph_meta.json"), "w"))
    print("FINISHED", dict(stats), flush=True)


if __name__ == "__main__":
    what, out = sys.argv[1], sys.argv[2]
    if what == "metar":
        nov, rest = sys.argv[3], sys.argv[4:]
    else:
        nov, rest = None, sys.argv[3:]
    first = date.fromisoformat(rest[0] if rest else "2026-06-01")
    last = date.fromisoformat(rest[1] if len(rest) > 1 else "2026-10-31")
    fetch_metar(out, nov, first, last) if what == "metar" else fetch_market(out, first, last)
