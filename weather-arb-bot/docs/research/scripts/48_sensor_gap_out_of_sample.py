"""Out-of-sample run of `34_`'s sensor-crossing rule on dates it never saw (R-2026-12-10a).

R-2026-11-29i found that IEM's archived one-minute ASOS readings cross a bucket's
top ~40 min before the killing METAR, and that buying NO at the mid one minute
after the first crossing made +13.0¢/share in 2–26 Nov (margin 1°F, t 7.9). The
rule and the pass bar were fixed on 29 Nov; only the dates change here.

`34_` itself is run unchanged: this script only fills the caches it reads, for
a new date range, and scores what it writes.

    # 1. closed events (00_, newest first) into <RAW>/gamma, then keep the US days:
    python -I 00_fetch_gamma_closed_events.py <RAW> 12
    python -I 48_sensor_gap_out_of_sample.py fetch <DATA> <RAW> 2026-11-27 2026-12-08
    # 2. 1-minute YES mids for those events, then the unchanged rule:
    python -I 04_fetch_minute_prices.py <DATA>
    python -I 34_one_minute_sensor_vs_market.py <DATA>
    # 3. the pre-registered scoring (clustered by city-day), halves, per city:
    python -I 48_sensor_gap_out_of_sample.py report <DATA>

`fetch` writes `<DATA>/gamma/closed_0.json` (the 11 US cities, the chosen local
days), `<DATA>/metar_rcpt/<ICAO>.json` (aviationweather, routine + SPECI, with
receiptTime; it keeps ~4 weeks) and `<DATA>/asos1min/<ICAO>.csv` (IEM, 3-day
requests; it runs ~15–28 h behind — pick a last day whose local midnight is
covered at every station, which `fetch` checks and prints).
"""
import glob
import json
import os
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from importlib import import_module
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "team", "mispar"))


def us_cities():
    m16 = import_module("16_speci_settlement_check")
    return {c: v for c, v in m16.CITY.items() if v[2] == "F"}


def fetch(data, raw, first, last):
    import httpx
    first, last = date.fromisoformat(first), date.fromisoformat(last)
    us = us_cities()
    for sub in ("gamma", "metar_rcpt", "asos1min", "ph"):
        os.makedirs(os.path.join(data, sub), exist_ok=True)
    keep = {}
    for f in glob.glob(os.path.join(raw, "gamma", "closed_*.json")):
        for e in json.load(open(f)) or []:
            s = e.get("slug", "") if isinstance(e, dict) else ""
            if "highest-temperature-in-" not in s:
                continue
            city = s.split("highest-temperature-in-")[1].split("-on-")[0]
            day = datetime.strptime(s.rsplit("-on-", 1)[1], "%B-%d-%Y").date()
            if city in us and first <= day <= last:
                keep[s] = e
    json.dump(list(keep.values()), open(os.path.join(data, "gamma", "closed_0.json"), "w"))
    per = defaultdict(int)
    for s in keep:
        per[s.split("highest-temperature-in-")[1].split("-on-")[0]] += 1
    print(f"events kept: {len(keep)} ({dict(sorted(per.items()))})")

    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=120) as cl:
        for city, (icao, zone, _u) in sorted(us.items()):
            recs = {}
            end = datetime(first.year, first.month, first.day, tzinfo=timezone.utc)
            stop = datetime(last.year, last.month, last.day, tzinfo=timezone.utc) + timedelta(days=3)
            while end < stop:
                end += timedelta(days=2)
                r = cl.get("https://aviationweather.gov/api/data/metar",
                           params={"ids": icao, "format": "json", "date": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                   "hours": 48})
                rows = r.json() if r.status_code == 200 and r.text.startswith("[") else []
                if len(rows) >= 400:
                    print(f"  warning: {icao} request ending {end:%d %b} hit the 400-record cap")
                for x in rows:
                    recs[(x["obsTime"], x["rawOb"])] = {k: x.get(k) for k in ("obsTime", "receiptTime", "metarType",
                                                                              "rawOb")}
                time.sleep(0.2)
            json.dump(sorted(recs.values(), key=lambda x: x["obsTime"]),
                      open(os.path.join(data, "metar_rcpt", f"{icao}.json"), "w"))

            parts = []
            d0 = datetime(first.year, first.month, first.day, tzinfo=timezone.utc) - timedelta(days=1)
            d_end = datetime(last.year, last.month, last.day, tzinfo=timezone.utc) + timedelta(days=2)
            while d0 < d_end:
                d1 = min(d0 + timedelta(days=3), d_end)
                for attempt in range(4):
                    try:
                        r = cl.get("https://mesonet.agron.iastate.edu/cgi-bin/request/asos1min.py",
                                   params={"station": icao[1:], "vars": "tmpf", "sts": d0.strftime("%Y-%m-%dT%H:%MZ"),
                                           "ets": d1.strftime("%Y-%m-%dT%H:%MZ"), "sample": "1min",
                                           "what": "download", "delim": "comma"})
                        r.raise_for_status()
                        break
                    except httpx.HTTPError:
                        if attempt == 3:
                            raise
                        time.sleep(10 * (attempt + 1))
                lines = r.text.splitlines()
                parts += lines if not parts else lines[1:]
                d0 = d1
                time.sleep(1)
            open(os.path.join(data, "asos1min", f"{icao}.csv"), "w").write("\n".join(parts) + "\n")
            last_row = parts[-1].split(",")[2] if len(parts) > 1 else "none"
            day_end = datetime(last.year, last.month, last.day, tzinfo=ZoneInfo(zone)) + timedelta(days=1)
            ok = last_row != "none" and datetime.strptime(last_row, "%Y-%m-%d %H:%M").replace(
                tzinfo=timezone.utc) >= day_end - timedelta(minutes=5)
            print(f"  {city:14} {icao}: {len(recs)} reports, {len(parts) - 1} one-minute rows, last {last_row} UTC "
                  f"({'covers' if ok else 'DOES NOT cover'} {last} local)")


def report(data):
    import statistics as st
    import stats_toolkit as tk
    u = json.load(open(os.path.join(data, "sensor_crossings.json")))
    days = sorted({e["day"] for e in u})
    cut = days[len(days) // 2]
    print(f"crossings file: {len(u)} rows, local days {days[0]}..{days[-1]} ({len(days)} days); halves split at {cut}")

    def line(name, rows, px="p1", cost=0.0):
        rows = [e for e in rows if e[px] is not None]
        if len(rows) < 2:
            print(f"  {name:40} n={len(rows)}")
            return None
        vals = [e["dead"] - (1 - e[px]) - cost for e in rows]
        r = tk.clustered_mean(vals, [e["city"] + e["day"] for e in rows])
        print(f"  {name:40} n={len(vals):4} city-days={len({e['city'] + e['day'] for e in rows}):3} "
              f"dead {st.mean(e['dead'] for e in rows):5.1%}  NO priced {st.mean(1 - e[px] for e in rows):.3f}  "
              f"edge {100 * r['mean']:+5.1f}¢ (t {r['t']:+.2f})")
        return r

    verdict = None
    for m in (1, 0):
        um = [e for e in u if e["margin"] == m]
        print(f"\nmargin {m}°F: {len(um)} crossings, {len(um) / len(days):.1f} a day")
        line("at the +1 min mid", um)
        r5 = line("at the +5 min mid  ← the pre-registered bar", um, "p5")
        line("at the +10 min mid", um, "p10")
        line("+5 min, minus 3¢ paid over the mid", um, "p5", 0.03)
        line(f"first half (< {cut}), +5 min", [e for e in um if e["day"] < cut], "p5")
        line(f"second half (≥ {cut}), +5 min", [e for e in um if e["day"] >= cut], "p5")
        line("≥ 10 min before the next report, +5 min", [e for e in um if e["to_next"] is None or e["to_next"] >= 10],
             "p5")
        if m == 1 and r5:
            verdict = r5["mean"] > 0 and r5["t"] > 2
        print("   per city at +5 min (edge ¢, n, dead):")
        by = defaultdict(list)
        for e in um:
            if e["p5"] is not None:
                by[e["city"]].append(e)
        for c, es in sorted(by.items()):
            print(f"     {c:14} {100 * st.mean(x['dead'] - (1 - x['p5']) for x in es):+6.1f}¢  n{len(es):3}  "
                  f"dead {st.mean(x['dead'] for x in es):.0%}")
    print(f"\nPRE-REGISTERED BAR (margin 1°F, +5 min mid, positive with clustered t > 2): "
          f"{'PASSES — the gap persists out of sample' if verdict else 'FAILS'}")


if __name__ == "__main__":
    if sys.argv[1] == "fetch":
        fetch(*sys.argv[2:6])
    else:
        report(sys.argv[2])
