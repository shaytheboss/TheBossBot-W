"""As-of timeline for one trade — what was known at the moment of entry, and what happened after.

For a post-mortem (`README.md` next to this file has the checklist). Public data
only: the market and its rules (Gamma), the settlement station's METARs
(aviationweather.gov — it keeps about four weeks), the bucket's 1-minute price
(CLOB). Nothing published after the entry is used to describe the entry: a
report counts as known when observed + PUBLISH_LAG minutes ≤ entry.

    python -I asof_timeline.py --city chicago --date 2026-11-06 --bucket "48-49°F" \\
        --side YES --entry "2026-11-06 21:45" [--tz Asia/Jerusalem] [--price 0.80] \\
        [--shadow <DATA>/shadow_in/shadow.csv]

--entry is in --tz (default Israel time). --shadow adds the bot's own model view
at the last hourly snapshot before the entry (Dashboard → Stats → Shadow study).
Prints a Markdown timeline.
"""
from __future__ import annotations

import argparse
import calendar
import csv
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

PUBLISH_LAG = 5  # minutes from observation to publication on aviationweather.gov
UA = {"User-Agent": "Mozilla/5.0"}
TZ = {  # city slug → local zone of the market day
    "amsterdam": "Europe/Amsterdam", "ankara": "Europe/Istanbul", "atlanta": "America/New_York",
    "austin": "America/Chicago", "beijing": "Asia/Shanghai", "buenos-aires": "America/Argentina/Buenos_Aires",
    "busan": "Asia/Seoul", "cape-town": "Africa/Johannesburg", "chengdu": "Asia/Shanghai",
    "chicago": "America/Chicago", "chongqing": "Asia/Shanghai", "dallas": "America/Chicago",
    "denver": "America/Denver", "guangzhou": "Asia/Shanghai", "helsinki": "Europe/Helsinki",
    "hong-kong": "Asia/Hong_Kong", "houston": "America/Chicago", "istanbul": "Europe/Istanbul",
    "jeddah": "Asia/Riyadh", "jinan": "Asia/Shanghai", "karachi": "Asia/Karachi",
    "kuala-lumpur": "Asia/Kuala_Lumpur", "london": "Europe/London", "los-angeles": "America/Los_Angeles",
    "lucknow": "Asia/Kolkata", "madrid": "Europe/Madrid", "manila": "Asia/Manila",
    "mexico-city": "America/Mexico_City", "miami": "America/New_York", "milan": "Europe/Rome",
    "moscow": "Europe/Moscow", "munich": "Europe/Berlin", "nyc": "America/New_York",
    "panama-city": "America/Panama", "paris": "Europe/Paris", "qingdao": "Asia/Shanghai",
    "san-francisco": "America/Los_Angeles", "sao-paulo": "America/Sao_Paulo", "seattle": "America/Los_Angeles",
    "seoul": "Asia/Seoul", "shanghai": "Asia/Shanghai", "shenzhen": "Asia/Shanghai",
    "singapore": "Asia/Singapore", "taipei": "Asia/Taipei", "tel-aviv": "Asia/Jerusalem",
    "tokyo": "Asia/Tokyo", "toronto": "America/Toronto", "warsaw": "Europe/Warsaw",
    "wellington": "Pacific/Auckland", "wuhan": "Asia/Shanghai", "zhengzhou": "Asia/Shanghai",
}
SHADOW_CITY = {"nyc": "New York", "sao-paulo": "São Paulo"}
T_GROUP = re.compile(r"\sT([01])(\d{3})([01])(\d{3})\b")
BODY = re.compile(r"\s(M?\d{2})/(M?\d{2})?(?=\s)")


def temp_c(raw):
    m = T_GROUP.search(raw)
    if m:
        return (-1 if m.group(1) == "1" else 1) * int(m.group(2)) / 10
    m = BODY.search(" " + raw.split(" RMK")[0] + " ")
    if m:
        v = m.group(1)
        return -int(v[1:]) if v.startswith("M") else int(v)
    return None


def whole(c, unit):
    v = c * 9 / 5 + 32 if unit == "F" else c
    return math.floor(v + 0.5 + 1e-9)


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


def fmt(ts, tz):
    return datetime.fromtimestamp(ts, timezone.utc).astimezone(tz).strftime("%d.%m %H:%M")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--bucket", required=True)
    ap.add_argument("--side", required=True, choices=["YES", "NO", "yes", "no"])
    ap.add_argument("--entry", required=True)
    ap.add_argument("--tz", default="Asia/Jerusalem")
    ap.add_argument("--price", type=float)
    ap.add_argument("--shadow")
    a = ap.parse_args()
    side = a.side.upper()
    day = datetime.strptime(a.date, "%Y-%m-%d").date()
    city_tz = ZoneInfo(TZ[a.city])
    entry = datetime.strptime(a.entry, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(a.tz))
    t_entry = int(entry.timestamp())
    slug = f"highest-temperature-in-{a.city}-on-{calendar.month_name[day.month].lower()}-{day.day}-{day.year}"

    with httpx.Client(headers=UA, timeout=60) as cl:
        evs = cl.get("https://gamma-api.polymarket.com/events", params={"slug": slug}).json()
        if not evs:
            sys.exit(f"no event {slug}")
        ev = evs[0]
        desc = ev.get("description") or ""
        station = (re.search(r"[?&]ids=([A-Z0-9]{4})", desc) or re.search(r"/([A-Z]{4})\b", desc))
        station = station.group(1) if station else None
        unit = "F" if "whole degrees Fahrenheit" in desc else "C"
        buckets = {}
        for m in ev.get("markets") or []:
            import json as _j
            toks = m.get("clobTokenIds")
            toks = _j.loads(toks) if isinstance(toks, str) else (toks or [])
            outs = m.get("outcomes")
            outs = _j.loads(outs) if isinstance(outs, str) else (outs or [])
            prices = m.get("outcomePrices")
            prices = _j.loads(prices) if isinstance(prices, str) else (prices or [])
            yi = [o.lower() for o in outs].index("yes") if outs else 0
            won = (float(prices[yi]) >= 0.99) if prices and m.get("closed") else None
            buckets[m.get("groupItemTitle")] = dict(token=toks[yi] if toks else None, won=won,
                                                   range=bucket_range(m.get("groupItemTitle") or ""))
        if a.bucket not in buckets:
            sys.exit(f"bucket {a.bucket!r} not in {sorted(buckets)}")
        b = buckets[a.bucket]
        lo, hi = b["range"]
        day_start = datetime(day.year, day.month, day.day, tzinfo=city_tz)
        day_end = day_start + timedelta(days=1)
        # METARs of the local day (4-day windows; one station per request)
        reps = {}
        if station and "aviationweather" in desc:
            r = cl.get("https://aviationweather.gov/api/data/metar",
                       params={"ids": station, "format": "json",
                               "date": (day_end + timedelta(hours=2)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                               "hours": 30})
            for x in (r.json() if r.status_code == 200 and r.text.startswith("[") else []):
                reps[(x["obsTime"], x["rawOb"])] = x
        rows = sorted((x["obsTime"], x["rawOb"], x.get("metarType")) for x in reps.values()
                      if day_start.timestamp() <= x["obsTime"] < day_end.timestamp())
        # prices: the bucket's YES mid, 1-minute, from 2 days before the day to its end
        ph = cl.get("https://clob.polymarket.com/prices-history",
                    params={"market": b["token"], "startTs": int((day_start - timedelta(days=2)).timestamp()),
                            "endTs": int((day_end + timedelta(hours=6)).timestamp()), "fidelity": 1}).json()
        hist = [(p["t"], p["p"]) for p in ph.get("history", [])]

    def price_at(t):
        best = None
        for ts, p in hist:
            if ts <= t:
                best = p
            else:
                break
        return best

    routine = [(ts, temp_c(raw)) for ts, raw, typ in rows if not raw.startswith("SPECI") and typ != "SPECI"]
    routine = [(ts, c) for ts, c in routine if c is not None]
    known = [(ts, c) for ts, c in routine if ts + 60 * PUBLISH_LAG <= t_entry]
    v_known = whole(max(c for _, c in known), unit) if known else None
    v_final = whole(max(c for _, c in routine), unit) if routine else None
    status_at_entry = (None if v_known is None else
                       "already DEAD (the max had passed its top)" if v_known > hi else
                       "already REACHED (the max is inside it)" if v_known >= lo else
                       "not reached yet")
    out = [f"# As-of timeline — {a.city} {a.date}, {side} {a.bucket}", "",
           f"**Rules:** settles on {'routine METARs at ' + station if 'aviationweather' in desc else desc[:120]}"
           f" (°{unit}; SPECI {'excluded' if 'SPECI' in desc else 'n/a'}). Market day = {day_start:%d.%m} local "
           f"({city_tz.key}).",
           f"**Entry:** {entry:%d.%m %H:%M} {a.tz} = {fmt(t_entry, city_tz)} local"
           + (f", paid {a.price:.2f}" if a.price else ""),
           "", "## Known at entry", ""]
    p_entry = price_at(t_entry)
    out.append(f"- YES mid at entry: **{p_entry:.3f}**" if p_entry is not None else "- no price at entry")
    if known:
        out.append(f"- routine METARs published by then: {len(known)}; max so far "
                   f"{max(c for _, c in known)}°C → **{v_known}°{unit}** — the bucket was {status_at_entry}")
        last = known[-1]
        out.append(f"- last routine report known: {fmt(last[0], city_tz)} local, {last[1]}°C")
    elif rows:
        out.append("- no routine report of the day had been published yet")
    else:
        out.append("- METARs not available (aviationweather keeps ~4 weeks; or not a METAR market)")
    specis = [(ts, temp_c(raw)) for ts, raw, typ in rows if (raw.startswith("SPECI") or typ == "SPECI")
              and ts + 60 * PUBLISH_LAG <= t_entry]
    if specis:
        top = max(specis, key=lambda x: x[1] or -99)
        out.append(f"- SPECI reports known (do NOT count): {len(specis)}, highest {top[1]}°C at "
                   f"{fmt(top[0], city_tz)} → {whole(top[1], unit)}°{unit}")
    if a.shadow:
        out += shadow_view(a.shadow, a.city, a.bucket, entry)
    out += ["", "## What happened after", ""]
    if routine:
        decisive = next(ts for ts, c in routine if whole(c, unit) == v_final)
        out.append(f"- settlement reading (routine max): **{v_final}°{unit}**, first reached at "
                   f"{fmt(decisive, city_tz)} local ({'after' if decisive + 60 * PUBLISH_LAG > t_entry else 'before'} the entry)")
    won = b["won"]
    out.append(f"- the bucket {'WON' if won else 'LOST' if won is False else 'is not settled'} → "
               f"the {side} bet {'won' if (won == (side == 'YES')) else 'lost' if won is not None else '?'}")
    for lag in (15, 60, 180):
        p = price_at(t_entry + 60 * lag)
        if p is not None:
            out.append(f"- YES mid +{lag} min: {p:.3f}")
    moves = [(t, p) for t, p in hist if t >= t_entry]
    if moves:
        hi_p, lo_p = max(moves, key=lambda x: x[1]), min(moves, key=lambda x: x[1])
        out.append(f"- YES range after entry: {lo_p[1]:.3f} ({fmt(lo_p[0], city_tz)}) – "
                   f"{hi_p[1]:.3f} ({fmt(hi_p[0], city_tz)}) local")
    out += ["", "## Routine reports of the day (local time, °C → settled °" + unit + ")", ""]
    out += [f"- {fmt(ts, city_tz)} {c}°C → {whole(c, unit)}" + ("  ← known at entry" if ts + 60 * PUBLISH_LAG <= t_entry else "")
            for ts, c in routine]
    print("\n".join(out))


def shadow_view(path, city, bucket, entry):
    name = SHADOW_CITY.get(city, " ".join(w.capitalize() for w in city.split("-")))
    best = None
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r.get("city") != name or r.get("bucket") != bucket:
                continue
            t = datetime.fromisoformat(r["taken_at"].replace("Z", "+00:00"))
            if t <= entry and (best is None or t > best[0]):
                best = (t, r)
    if not best:
        return ["- the bot's shadow study has no snapshot of this bucket before the entry"]
    t, r = best
    keys = ("model_p", "v2_p", "market_p", "bid", "ask", "forecast_high_f")
    return [f"- the bot's view at {t:%d.%m %H:%M} UTC (last hourly snapshot before entry): "
            + ", ".join(f"{k} {r.get(k)}" for k in keys if r.get(k) not in (None, ""))]


if __name__ == "__main__":
    main()
