"""Who moves the price before the report, and on what clock? (R-2026-12-19a)

The owner (18.12): "other users see the information before everyone — they move
the market and close positions before the official report. Where do they see
it?" `32_` and `35_` showed that in every city the dead bucket is repriced
before aviationweather publishes the killing report, and in some cities before
the observation itself. This script names the wallets that do it, and times
their trades against each candidate source:

* O, the killing report's observation time, and R, its aviationweather receipt;
* the minute of the UTC 10-minute cycle (national 10-minute feeds publish on
  one, e.g. HKO at minute ~8, R-2026-12-17a);
* in the US, the first minute the ASOS *reported* temperature crosses the
  bucket's top: the rounded 5-minute mean of IEM's one-minute readings
  (R-2026-12-16b found the price falls ~3.5 min after that).

An "informed" trade is a taker trade toward the bucket's death — YES sold or NO
bought at an implied YES ≥ 5¢ — in [O − 60 min, R + 2 min]. Offline: reads
`<DATA>/gamma/` (`00_`), `<DATA>/metar_rcpt/` (`32_`), `<DATA>/trades_rcpt/`
(`32_`) and `<DATA>/asos1min/` (`34_`). November 2–26.

    python -I 54_who_moves_first.py <DATA>
"""
import csv
import glob
import json
import math
import os
import statistics as st
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from importlib import import_module
from zoneinfo import ZoneInfo

S = sys.argv[1]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_argv, sys.argv = sys.argv, ["16_", S]
m16 = import_module("16_speci_settlement_check")
sys.argv = _argv
CITY, temp_c, whole, parse_bucket = m16.CITY, m16.temp_c, m16.whole, m16.parse_bucket
MIN_YES = 0.05


def events():
    evs = {}
    for f in glob.glob(os.path.join(S, "gamma", "closed_*.json")):
        for e in json.load(open(f)) or []:
            if isinstance(e, dict) and "highest-temperature-in-" in e.get("slug", ""):
                evs[e["slug"]] = e
    out = []
    for slug, e in evs.items():
        city = slug.split("highest-temperature-in-")[1].split("-on-")[0]
        if city not in CITY:
            continue
        icao, zone, unit = CITY[city]
        day = datetime.strptime(slug.rsplit("-on-", 1)[1], "%B-%d-%Y").date()
        if not (2 <= day.day <= 26 and day.month == 11):
            continue
        tz = ZoneInfo(zone)
        d0 = datetime(day.year, day.month, day.day, tzinfo=tz).timestamp()
        p = os.path.join(S, "metar_rcpt", f"{icao}.json")
        if not os.path.exists(p):
            continue
        routine = []
        for x in json.load(open(p)):
            raw = x.get("rawOb") or ""
            if raw.startswith("SPECI") or x.get("metarType") == "SPECI" or not x.get("receiptTime"):
                continue
            if not d0 <= x["obsTime"] < d0 + 86400:
                continue
            c, _ = temp_c(raw)
            if c is not None:
                r = datetime.fromisoformat(x["receiptTime"].replace(" ", "T").replace("Z", "")).replace(
                    tzinfo=timezone.utc).timestamp()
                routine.append((x["obsTime"], whole(c, unit), r))
        buckets = []
        for m in e.get("markets", []):
            try:
                toks, pr = json.loads(m["clobTokenIds"]), json.loads(m["outcomePrices"])
                yi = [o.lower() for o in json.loads(m["outcomes"])].index("yes")
            except (KeyError, ValueError, TypeError):
                continue
            buckets.append(dict(label=m.get("groupItemTitle"), range=parse_bucket(m.get("groupItemTitle") or ""),
                                cid=m["conditionId"], yes=toks[yi], won=float(pr[yi]) >= 0.99))
        prev = -999
        for ot, v, r in sorted(routine):
            if v <= prev:
                continue
            for b in buckets:
                lo, hi = b["range"]
                if hi < 10 ** 6 and prev <= hi < v:
                    out.append(dict(city=city, icao=icao, unit=unit, day=day.isoformat(), label=b["label"],
                                    cid=b["cid"], yes=b["yes"], won=b["won"], obs=ot, rcpt=r, top=hi))
            prev = v
    return out


_ONE_MIN = {}


def asos_5min_cross(icao, top_f, t_from, t_to):
    """First minute in [t_from, t_to] at which the rounded 5-minute mean of the one-minute readings
    exceeds the bucket's top (whole °F) — when the ASOS *reported* temperature crosses."""
    cache = _ONE_MIN
    if icao not in cache:
        one = {}
        p = os.path.join(S, "asos1min", f"{icao}.csv")
        if os.path.exists(p):
            for row in csv.DictReader(open(p)):
                try:
                    t = datetime.strptime(row["valid(UTC)"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
                    one[int(t.timestamp())] = float(row["tmpf"])
                except (ValueError, KeyError, TypeError):
                    pass
        cache[icao] = one
    one = cache[icao]
    if not one:
        return None
    for t in range(int(t_from) - int(t_from) % 60, int(t_to) + 60, 60):
        v = [one.get(t - 60 * k) for k in range(5)]
        v = [x for x in v if x is not None]
        if len(v) >= 4 and math.floor(sum(v) / len(v) + 0.5) > top_f:
            return t
    return None


def main():
    evs = events()
    print(f"{len(evs)} dead-bucket events, 2–26 Nov ({len({e['city'] for e in evs})} cities)")
    rows = []
    for e in evs:
        p = os.path.join(S, "trades_rcpt", e["cid"][:18] + ".json")
        if not os.path.exists(p):
            continue
        cross = asos_5min_cross(e["icao"], e["top"], e["obs"] - 3600, e["obs"]) if e["unit"] == "F" else None
        for t in json.load(open(p)):
            is_yes = t.get("token_id") == e["yes"]
            yes_px = t["price"] if is_yes else 1 - t["price"]
            toward_death = (is_yes and t.get("side") == "SELL") or (not is_yes and t.get("side") == "BUY")
            ts = t["timestamp"]
            if not toward_death or yes_px < MIN_YES or not e["obs"] - 3600 <= ts <= e["rcpt"] + 120:
                continue
            rows.append(dict(city=e["city"], wallet=t.get("proxy_wallet", "?"), name=t.get("name") or
                             t.get("pseudonym") or "", ts=ts, dO=(ts - e["obs"]) / 60, dR=(ts - e["rcpt"]) / 60,
                             usd=t["size"] * (t["price"]), yes_px=yes_px, m10=datetime.fromtimestamp(ts, timezone.utc)
                             .minute % 10, dX=None if cross is None else (ts - cross) / 60, ev=e["cid"]))
    print(f"{len(rows)} informed trades (YES sold / NO bought at implied YES ≥ 5¢, O − 60 min … R + 2 min), "
          f"${sum(r['usd'] for r in rows):,.0f}")

    print("\nWhen, per city (share of informed $):  before O−15 | O−15…O | O…R | after R")
    by_city = defaultdict(list)
    for r in rows:
        by_city[r["city"]].append(r)
    for city, rs in sorted(by_city.items(), key=lambda kv: -sum(r["usd"] for r in kv[1])):
        tot = sum(r["usd"] for r in rs)
        sh = [sum(r["usd"] for r in rs if lo <= r["dO"] < hi) / tot for lo, hi in ((-99, -15), (-15, 0))]
        sh.append(sum(r["usd"] for r in rs if r["dO"] >= 0 and r["dR"] < 0) / tot)
        sh.append(sum(r["usd"] for r in rs if r["dR"] >= 0) / tot)
        m10 = Counter(r["m10"] for r in rs if r["dO"] < 0)
        n_pre = sum(m10.values())
        top3 = sum(c for _, c in m10.most_common(3))
        mode = ",".join(str(k) for k, _ in m10.most_common(3))
        print(f"  {city:14} ${tot:7,.0f} n{len(rs):4} | {sh[0]:4.0%} {sh[1]:4.0%} {sh[2]:4.0%} {sh[3]:4.0%} | "
              f"before O, UTC minute mod 10: top-3 {mode} hold {top3}/{n_pre}"
              + (f" ({top3 / n_pre:.0%}; uniform 30%)" if n_pre else ""))

    us = [r for r in rows if r["dX"] is not None and r["dO"] < 0]
    if us:
        d = sorted(r["dX"] for r in us)
        print(f"\nUS, informed trades before O: minutes after the ASOS *reported* (5-min mean) crossing — "
              f"n {len(d)}, median {st.median(d):+.1f}, quartiles {d[len(d) // 4]:+.1f} / {d[3 * len(d) // 4]:+.1f}")
        hist = Counter(int(math.floor(x)) for x in d if -10 <= x < 20)
        print("  histogram (minute: count): " + " ".join(f"{k}:{hist[k]}" for k in range(-5, 15)))

    print("\nTop wallets by informed $ (before receipt):")
    by_w = defaultdict(list)
    for r in rows:
        if r["dR"] < 0:
            by_w[r["wallet"]].append(r)
    for w, rs in sorted(by_w.items(), key=lambda kv: -sum(r["usd"] for r in kv[1]))[:15]:
        cities = Counter(r["city"] for r in rs).most_common(4)
        dO = st.median(r["dO"] for r in rs)
        pre = sum(1 for r in rs if r["dO"] < 0) / len(rs)
        dx = [r["dX"] for r in rs if r["dX"] is not None]
        m10 = Counter(r["m10"] for r in rs).most_common(2)
        print(f"  {w[:10]} {rs[0]['name'][:16]:16} ${sum(r['usd'] for r in rs):7,.0f} n{len(rs):4}  median t−O "
              f"{dO:+5.1f} min, before O {pre:4.0%}" + (f", t−ASOS-cross median {st.median(dx):+.1f}" if dx else "")
              + f" | minute mod 10 {m10} | {', '.join(f'{c}×{n}' for c, n in cities)}")
    json.dump(rows, open(os.path.join(S, "informed_trades.json"), "w"))


if __name__ == "__main__":
    main()
