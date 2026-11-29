"""Calling a dead bucket from the settlement station's own 5-minute reading,
before the routine METAR is published (R-2026-11-29e). US °F cities only.

api.weather.gov serves each ASOS station's readings during the hour (whole °C,
~4 an hour, kept ~7 days); the routine METAR that settles the market follows at
:51–:53. Pre-registered rule, fixed before looking at results:

  At a non-METAR reading of c °C (whole), the lowest settled °F it can mean is
  F_lo = whole((c − 0.5) × 9/5 + 32). A bucket whose top is below F_lo − margin
  is CALLED dead, if the routine METARs published so far have not killed it.
  Variants: margin 0 / 1 °F; one reading / two consecutive readings agreeing.

For each call: did the bucket win (should be ~never), and what was its YES mid
2, 5, 10 minutes after the reading (an alert to the owner needs a few minutes) and
when the next routine METAR was published. Profit per share of buying NO =
(1 − won) − (1 − YES mid − half-spread) = YES mid − half-spread − won.

Needs <DATA>/nws5/<ICAO>.json (fetched by this script if missing), metar_nov/,
ph/ (2–26 Nov); fetches METARs, Gamma events and minute prices it lacks.

    python -I 25_five_minute_precall.py <DATA> [first_day=2026-11-22] [last_day=2026-11-28]
"""
import json
import math
import os
import re
import statistics as st
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import numpy as np

S = sys.argv[1]
D0 = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date(2026, 11, 22)
D1 = date.fromisoformat(sys.argv[3]) if len(sys.argv) > 3 else date(2026, 11, 28)
US = {"atlanta": ("KATL", "America/New_York"), "austin": ("KAUS", "America/Chicago"),
      "chicago": ("KORD", "America/Chicago"), "dallas": ("KDAL", "America/Chicago"),
      "denver": ("KDEN", "America/Denver"), "houston": ("KHOU", "America/Chicago"),
      "los-angeles": ("KLAX", "America/Los_Angeles"), "miami": ("KMIA", "America/New_York"),
      "nyc": ("KLGA", "America/New_York"), "san-francisco": ("KSFO", "America/Los_Angeles"),
      "seattle": ("KSEA", "America/Los_Angeles")}
UA = {"User-Agent": "weather-research"}
T_GROUP = re.compile(r"\sT([01])(\d{3})[01]\d{3}\b")
BODY = re.compile(r"\s(M?\d{2})/(M?\d{2})?(?=\s)")
HALF_SPREAD = 0.01   # at YES prices under ~15¢ (see 06_ for the bands); stress-tested below
LAGS = (2, 5, 10)


def whole_f(c):
    return math.floor(c * 9 / 5 + 32 + 0.5 + 1e-9)


def temp_c(raw):
    m = T_GROUP.search(raw)
    if m:
        return (-1 if m.group(1) == "1" else 1) * int(m.group(2)) / 10
    m = BODY.search(" " + raw.split(" RMK")[0] + " ")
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


def load_inputs(cl):
    nws, metars, markets, prices = {}, {}, {}, {}
    meta = json.load(open(os.path.join(S, "ph", "ph_meta.json")))
    z = np.load(os.path.join(S, "ph", "ph_series.npz"))
    for city, (icao, zone) in US.items():
        p = os.path.join(S, "nws5", f"{icao}.json")
        nws[city] = json.load(open(p))
        recs = {}
        mp = os.path.join(S, "metar_nov", f"{icao}.json")
        for x in (json.load(open(mp)) if os.path.exists(mp) else []):
            recs[(x["obsTime"], x["rawOb"])] = x
        end = datetime(D1.year, D1.month, D1.day, tzinfo=timezone.utc) + timedelta(days=2)
        r = cl.get("https://aviationweather.gov/api/data/metar",
                   params={"ids": icao, "format": "json", "date": end.strftime("%Y-%m-%dT%H:%M:%SZ"), "hours": 96})
        for x in (r.json() if r.status_code == 200 and r.text.startswith("[") else []):
            recs[(x["obsTime"], x["rawOb"])] = x
        metars[city] = sorted(recs.values(), key=lambda x: x["obsTime"])
        d = D0
        while d <= D1:
            bk = {m["bucket"]: (bucket_range(m["bucket"]), m["token"], m["yes_won"]) for m in meta
                  if m["city"] == city and m["day"] == d.isoformat()}
            if not bk:
                slug = f"highest-temperature-in-{city}-on-{d:%B}-{d.day}-{d.year}".lower()
                evs = cl.get("https://gamma-api.polymarket.com/events", params={"slug": slug}).json()
                for m in (evs[0]["markets"] if evs else []):
                    toks = json.loads(m["clobTokenIds"])
                    outs = json.loads(m["outcomes"])
                    pr = json.loads(m["outcomePrices"]) if m.get("outcomePrices") else None
                    yi = [o.lower() for o in outs].index("yes")
                    won = (float(pr[yi]) >= 0.99) if (pr and m.get("closed")) else None
                    bk[m["groupItemTitle"]] = (bucket_range(m["groupItemTitle"]), toks[yi], won)
            markets[(city, d)] = bk
            day0 = datetime(d.year, d.month, d.day, tzinfo=ZoneInfo(zone))
            for b, (_, tok, _) in bk.items():
                k = f"t_{tok}"
                if k in z.files:
                    prices[tok] = (z[k], z[f"p_{tok}"].astype(float))
                else:
                    h = cl.get("https://clob.polymarket.com/prices-history",
                               params={"market": tok, "startTs": int(day0.timestamp()),
                                       "endTs": int((day0 + timedelta(days=1, hours=2)).timestamp()),
                                       "fidelity": 1}).json().get("history", [])
                    prices[tok] = (np.array([x["t"] for x in h]), np.array([x["p"] for x in h], dtype=float))
                    time.sleep(0.05)
            d += timedelta(days=1)
    return nws, metars, markets, prices


def price_at(prices, tok, t):
    tt, pp = prices.get(tok, (np.array([]), np.array([])))
    i = np.searchsorted(tt, t, side="right") - 1
    return None if i < 0 else float(pp[i])


def main():
    with httpx.Client(headers=UA, timeout=60) as cl:
        nws, metars, markets, prices = load_inputs(cl)
    calls = []
    for (city, d), bk in markets.items():
        if not bk or any(w is None for _, _, w in bk.values()):
            continue                                       # not settled yet
        icao, zone = US[city]
        tz = ZoneInfo(zone)
        day0 = datetime(d.year, d.month, d.day, tzinfo=tz).timestamp()
        day1 = day0 + 86400
        routine = []
        for x in metars[city]:
            raw = x.get("rawOb") or ""
            if day0 <= x["obsTime"] < day1 and not raw.startswith("SPECI") and x.get("metarType") != "SPECI":
                c = temp_c(raw)
                if c is not None:
                    routine.append((x["obsTime"], whole_f(c)))
        if len(routine) < 12:
            continue
        readings = []
        for r in nws[city]:
            if r["raw"] or r["c"] is None:
                continue                                   # the METARs themselves are not the signal
            t = datetime.fromisoformat(r["t"]).timestamp()
            if day0 <= t < day1:
                readings.append((t, float(r["c"])))
        readings.sort()
        for margin in (0, 1):
            for confirm in (1, 2):
                called = set()
                for i, (t, c) in enumerate(readings):
                    if confirm == 2 and (i == 0 or readings[i - 1][1] < c or t - readings[i - 1][0] > 1800):
                        continue                           # needs the previous reading at or above it
                    f_lo = whole_f(c - 0.5)
                    pub = [(ot, f) for ot, f in routine if ot + 300 <= t]   # METARs public by then
                    v_known = max((f for _, f in pub), default=-999)
                    nxt = next((ot for ot, _ in routine if ot + 300 > t), None)
                    for b, ((lo, hi), tok, won) in bk.items():
                        if b in called or not (hi < f_lo - margin) or hi < v_known:
                            continue
                        called.add(b)
                        mids = {lag: price_at(prices, tok, t + 60 * lag) for lag in LAGS}
                        mid_pub = price_at(prices, tok, nxt + 300) if nxt else None
                        calls.append(dict(city=city, day=d.isoformat(), bucket=b, margin=margin, confirm=confirm,
                                          won=bool(won), c=c, f_lo=f_lo, hi=hi,
                                          hour=datetime.fromtimestamp(t, tz).hour, mids=mids, mid_pub=mid_pub,
                                          mins_to_metar=None if nxt is None else round((nxt + 300 - t) / 60)))
    print(f"US city-days with settled markets {D0}..{D1}: "
          f"{len({(c['city'], c['day']) for c in calls})} with at least one call")
    for margin in (0, 1):
        for confirm in (1, 2):
            ev = [c for c in calls if c["margin"] == margin and c["confirm"] == confirm]
            if not ev:
                continue
            lost = sum(c["won"] for c in ev)
            line = [f"margin {margin}°F, {confirm} reading(s): {len(ev)} calls, bucket won {lost} "
                    f"({100 * lost / len(ev):.1f}%), median {st.median(c['mins_to_metar'] or 0 for c in ev)} min "
                    f"before the METAR is public"]
            for lag in LAGS:
                v = [(c["mids"][lag], c["won"]) for c in ev if c["mids"][lag] is not None]
                if v:
                    pnl = [m - HALF_SPREAD - w for m, w in v]
                    pnl3 = [m - 0.03 - w for m, w in v]
                    rich = [m for m, _ in v if m >= 0.05]
                    line.append(f"   +{lag} min: YES mid mean {100 * st.mean(m for m, _ in v):.2f}¢, ≥5¢ in "
                                f"{len(rich)}; NO profit/share {100 * st.mean(pnl):+.2f}¢ (1¢ half-spread), "
                                f"{100 * st.mean(pnl3):+.2f}¢ (3¢); on ≥5¢ only: "
                                f"{100 * st.mean([m - HALF_SPREAD - w for m, w in v if m >= .05]):+.2f}¢ n={len(rich)}"
                                if rich else f"   +{lag} min: YES mid mean {100 * st.mean(m for m, _ in v):.2f}¢")
            pv = [c["mid_pub"] for c in ev if c["mid_pub"] is not None]
            if pv:
                line.append(f"   when the METAR is public: YES mid mean {100 * st.mean(pv):.2f}¢")
            print("\n".join(line))
    bad = [c for c in calls if c["won"]]
    if bad:
        print("\ncalled dead but WON:")
        for c in bad[:12]:
            print(f"  {c['city']} {c['day']} {c['bucket']} margin {c['margin']} confirm {c['confirm']}: "
                  f"reading {c['c']}°C → ≥{c['f_lo']}°F vs top {c['hi']}")
    json.dump(calls, open(os.path.join(S, "precall_calls.json"), "w"), default=str)


if __name__ == "__main__":
    main()
