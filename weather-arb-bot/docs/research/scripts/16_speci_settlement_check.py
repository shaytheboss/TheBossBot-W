"""SPECI and settlement, November 2026 (R-2026-11-28d).

Three questions, on every closed temperature market of 2–26 Nov except Hong Kong:
  1. Which reading matches the settled bucket — the rule's (routine METARs only)
     or one that also counts SPECI reports (what the bot's collector stores)?
  2. On how many city-days does counting SPECI move the value into another bucket?
  3. On those days, what did the market do after the SPECI was published — did
     it price the SPECI bucket as if it counted?

Needs <DATA>/ph/ph_meta.json and ph_series.npz (`04_fetch_minute_prices.py`).
Fetches METARs from aviationweather.gov history (`date=`+`hours=`, capped at
400 records a request, reaches back to ~2 Nov) into <DATA>/metar_nov/, once.

    python -I 16_speci_settlement_check.py <DATA>
"""
import json
import math
import os
import re
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import numpy as np

S = sys.argv[1]
CITY = {  # slug: (station, zone, unit)
    "amsterdam": ("EHAM", "Europe/Amsterdam", "C"), "ankara": ("LTAC", "Europe/Istanbul", "C"),
    "atlanta": ("KATL", "America/New_York", "F"), "austin": ("KAUS", "America/Chicago", "F"),
    "beijing": ("ZBAA", "Asia/Shanghai", "C"), "buenos-aires": ("SAEZ", "America/Argentina/Buenos_Aires", "C"),
    "busan": ("RKPK", "Asia/Seoul", "C"), "cape-town": ("FACT", "Africa/Johannesburg", "C"),
    "chengdu": ("ZUUU", "Asia/Shanghai", "C"), "chicago": ("KORD", "America/Chicago", "F"),
    "chongqing": ("ZUCK", "Asia/Shanghai", "C"), "dallas": ("KDAL", "America/Chicago", "F"),
    "denver": ("KDEN", "America/Denver", "F"), "guangzhou": ("ZGGG", "Asia/Shanghai", "C"),
    "helsinki": ("EFHK", "Europe/Helsinki", "C"), "houston": ("KHOU", "America/Chicago", "F"),
    "istanbul": ("LTFM", "Europe/Istanbul", "C"), "jeddah": ("OEJN", "Asia/Riyadh", "C"),
    "karachi": ("OPKC", "Asia/Karachi", "C"), "kuala-lumpur": ("WMKK", "Asia/Kuala_Lumpur", "C"),
    "london": ("EGLC", "Europe/London", "C"), "los-angeles": ("KLAX", "America/Los_Angeles", "F"),
    "lucknow": ("VILK", "Asia/Kolkata", "C"), "madrid": ("LEMD", "Europe/Madrid", "C"),
    "manila": ("RPLL", "Asia/Manila", "C"), "mexico-city": ("MMMX", "America/Mexico_City", "C"),
    "miami": ("KMIA", "America/New_York", "F"), "milan": ("LIMC", "Europe/Rome", "C"),
    "moscow": ("UUWW", "Europe/Moscow", "C"), "munich": ("EDDM", "Europe/Berlin", "C"),
    "nyc": ("KLGA", "America/New_York", "F"), "panama-city": ("MPMG", "America/Panama", "C"),
    "paris": ("LFPB", "Europe/Paris", "C"), "qingdao": ("ZSQD", "Asia/Shanghai", "C"),
    "san-francisco": ("KSFO", "America/Los_Angeles", "F"), "sao-paulo": ("SBGR", "America/Sao_Paulo", "C"),
    "seattle": ("KSEA", "America/Los_Angeles", "F"), "seoul": ("RKSI", "Asia/Seoul", "C"),
    "shanghai": ("ZSPD", "Asia/Shanghai", "C"), "shenzhen": ("ZGSZ", "Asia/Shanghai", "C"),
    "singapore": ("WSSS", "Asia/Singapore", "C"), "taipei": ("RCSS", "Asia/Taipei", "C"),
    "tel-aviv": ("LLBG", "Asia/Jerusalem", "C"), "tokyo": ("RJTT", "Asia/Tokyo", "C"),
    "toronto": ("CYYZ", "America/Toronto", "C"), "warsaw": ("EPWA", "Europe/Warsaw", "C"),
    "wellington": ("NZWN", "Pacific/Auckland", "C"), "wuhan": ("ZHHH", "Asia/Shanghai", "C"),
}
T_GROUP = re.compile(r"\sT([01])(\d{3})([01])(\d{3})\b")
BODY = re.compile(r"\s(M?\d{2})/(M?\d{2})?(?=\s)")


def temp_c(raw):
    m = T_GROUP.search(raw)
    if m:
        return (-1 if m.group(1) == "1" else 1) * int(m.group(2)) / 10, True
    m = BODY.search(" " + raw.split(" RMK")[0] + " ")
    if m:
        v = m.group(1)
        return (-int(v[1:]) if v.startswith("M") else int(v)), False
    return None, False


def whole(c, unit):
    v = c * 9 / 5 + 32 if unit == "F" else c
    return math.floor(v + 0.5 + 1e-9)


def parse_bucket(lab):
    rng = re.match(r"\s*(-?\d+)\s*-\s*(-?\d+)", lab)  # "72-73°F" is 72..73, not 72 and -73
    if rng:
        return int(rng.group(1)), int(rng.group(2))
    nums = [int(x) for x in re.findall(r"-?\d+", lab.replace("°", " "))]
    if "or higher" in lab or "or above" in lab:
        return nums[0], 10 ** 6
    if "or below" in lab or "or lower" in lab:
        return -10 ** 6, nums[0]
    return (nums[0], nums[1]) if len(nums) == 2 else (nums[0], nums[0])


def bucket_of(v, buckets):
    for lab, (lo, hi) in buckets.items():
        if lo <= v <= hi:
            return lab
    return None


def price_at(z, tok, t):
    """Last 1-minute mid at or before t (None if no series)."""
    k = f"t_{tok}"
    if k not in z.files:
        return None
    tt, pp = z[k], z[f"p_{tok}"]
    i = np.searchsorted(tt, t, side="right") - 1
    return None if i < 0 else float(pp[i])


def crossing_events(city, day, unit, tz, rows, bk, z):
    """Moments knowable in real time: a report shows a value in a higher bucket than
    every routine report so far that day. kind = SPECI or routine (the control)."""
    buckets = {b: rng for b, (rng, _, _) in bk.items()}
    order = sorted(buckets, key=lambda b: buckets[b][0])
    out, run_max, seen = [], None, set()
    for ts, c, tg, speci, _raw in rows:
        v = whole(c, unit)
        b = bucket_of(v, buckets)
        cur = bucket_of(run_max, buckets) if run_max is not None else None
        if b is not None and (cur is None or order.index(b) > order.index(cur)) and (b, speci) not in seen \
                and run_max is not None:
            seen.add((b, speci))
            tok, won = bk[b][1], bk[b][2]
            ctok, cwon = bk[cur][1], bk[cur][2]
            local = datetime.fromtimestamp(ts, timezone.utc).astimezone(tz)
            out.append(dict(city=city, day=day, kind="SPECI" if speci else "routine", tgroup=tg,
                            hour=local.hour, bucket=b, won=won, cur_bucket=cur, cur_won=cwon,
                            cur_before=price_at(z, ctok, ts - 600), cur_p1=price_at(z, ctok, ts + 60),
                            cur_p5=price_at(z, ctok, ts + 300), cur_p15=price_at(z, ctok, ts + 900),
                            p_before=price_at(z, tok, ts - 600), p1=price_at(z, tok, ts + 60),
                            p5=price_at(z, tok, ts + 300), p15=price_at(z, tok, ts + 900),
                            p60=price_at(z, tok, ts + 3600)))
        if not speci:
            run_max = v if run_max is None else max(run_max, v)
    return out


def summarise_events(events):
    import statistics as st
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "team", "mispar"))
    from stats_toolkit import clustered_mean, wilson_ci
    print("\nreal-time crossing events (a report puts the day's value in a higher bucket than every routine so far)")
    for kind in ("SPECI", "routine"):
        ev = [e for e in events if e["kind"] == kind and e["p5"] is not None and e["p_before"] is not None]
        if not ev:
            continue
        k = sum(e["won"] for e in ev)
        lo, hi = wilson_ci(k, len(ev))
        print(f"  {kind}: {len(ev)} events on {len({(e['city'], e['day']) for e in ev})} city-days; "
              f"bucket won {k}/{len(ev)} = {100 * k / len(ev):.0f}% (95% CI {100 * lo:.0f}-{100 * hi:.0f}%); "
              f"YES mid before {st.mean(e['p_before'] for e in ev):.3f}, +1m {st.mean(e['p1'] for e in ev):.3f}, "
              f"+5m {st.mean(e['p5'] for e in ev):.3f}, +15m {st.mean(e['p15'] for e in ev):.3f}, "
              f"+60m {st.mean(e['p60'] for e in ev if e['p60'] is not None):.3f}")
        for lag in ("p1", "p5", "p15"):
            pnl = [(1 - e["won"]) - (1 - e[lag]) for e in ev]  # buy NO at the mid
            r = clustered_mean(pnl, [(e["city"], e["day"]) for e in ev])
            print(f"      buy NO at {lag[1:]}m, at the mid: {100 * r['mean']:+.1f}c/share "
                  f"(t {r['t']:.2f}, {r['clusters']} city-days); after a 5c half-spread "
                  f"{100 * (r['mean'] - 0.05):+.1f}c")
        evc = [e for e in ev if e["cur_p5"] is not None and e["cur_before"] is not None]
        kc = sum(e["cur_won"] for e in evc)
        print(f"    the routine-max bucket (still alive under the rule): won {kc}/{len(evc)} "
              f"({100 * kc / max(len(evc), 1):.0f}%); YES mid before {st.mean(e['cur_before'] for e in evc):.3f}, "
              f"+1m {st.mean(e['cur_p1'] for e in evc):.3f}, +5m {st.mean(e['cur_p5'] for e in evc):.3f}, "
              f"+15m {st.mean(e['cur_p15'] for e in evc):.3f}")
        for lag in ("cur_p1", "cur_p5", "cur_p15"):
            pnl = [e["cur_won"] - e[lag] for e in evc]  # buy YES on the routine-max bucket at the mid
            r = clustered_mean(pnl, [(e["city"], e["day"]) for e in evc])
            print(f"      buy YES on it at {lag[5:]}m, at the mid: {100 * r['mean']:+.1f}c/share "
                  f"(t {r['t']:.2f}, {r['clusters']} city-days); after a 5c half-spread "
                  f"{100 * (r['mean'] - 0.05):+.1f}c")
        if kind == "SPECI":
            for name, sel in (("SPECI with T-group", lambda e: e["tgroup"]),
                              ("SPECI body only (whole degC)", lambda e: not e["tgroup"]),
                              ("local hour < 12", lambda e: e["hour"] < 12),
                              ("local hour 12-15", lambda e: 12 <= e["hour"] < 16),
                              ("local hour >= 16", lambda e: e["hour"] >= 16)):
                sub = [e for e in ev if sel(e)]
                if sub:
                    kk = sum(e["won"] for e in sub)
                    sc = [e for e in sub if e["cur_p5"] is not None]
                    kc2 = sum(e["cur_won"] for e in sc)
                    print(f"      {name}: n {len(sub)}, SPECI bucket won {kk} ({100 * kk / len(sub):.0f}%), "
                          f"YES mid +5m {st.mean(e['p5'] for e in sub):.3f} | routine-max bucket won "
                          f"{kc2}/{len(sc)}, YES mid +5m {st.mean(e['cur_p5'] for e in sc) if sc else float('nan'):.3f}")
    return events


def fetch_metars():
    out_dir = os.path.join(S, "metar_nov")
    os.makedirs(out_dir, exist_ok=True)
    start = datetime(2026, 11, 1, tzinfo=timezone.utc)
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=60) as cl:
        for icao in sorted({v[0] for v in CITY.values()}):
            path = os.path.join(out_dir, f"{icao}.json")
            if os.path.exists(path):
                continue
            recs = {}
            for k in range(0, 28, 4):  # 4-day windows stay under the 400-record cap
                end = start + timedelta(days=k + 4)
                for attempt in range(4):
                    r = cl.get("https://aviationweather.gov/api/data/metar",
                               params={"ids": icao, "format": "json", "date": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                       "hours": 96})
                    if r.status_code == 200:
                        break
                    time.sleep(2 ** attempt)
                rows = r.json() if r.status_code == 200 else []
                if len(rows) >= 400:
                    print(f"  warning: {icao} window ending {end:%d.%m} hit the 400 cap", flush=True)
                for x in rows if isinstance(rows, list) else []:
                    recs[(x["obsTime"], x.get("rawOb"))] = {k2: x.get(k2) for k2 in ("obsTime", "metarType", "rawOb")}
            json.dump(sorted(recs.values(), key=lambda x: x["obsTime"]), open(path, "w"))
            print(f"  {icao}: {len(recs)} reports", flush=True)


def main():
    fetch_metars()
    meta = json.load(open(os.path.join(S, "ph", "ph_meta.json")))
    z = np.load(os.path.join(S, "ph", "ph_series.npz"))
    markets = defaultdict(dict)  # (city, day) -> {bucket: (lo, hi, token, won)}
    for m in meta:
        if m["city"] in CITY:
            markets[(m["city"], m["day"])][m["bucket"]] = (parse_bucket(m["bucket"]), m["token"], m["yes_won"])
    reports = {}
    for icao in {v[0] for v in CITY.values()}:
        reports[icao] = json.load(open(os.path.join(S, "metar_nov", f"{icao}.json")))
    stats = defaultdict(int)
    diff_days, mismatches, events = [], [], []
    for (city, day), bk in sorted(markets.items()):
        icao, zone, unit = CITY[city]
        tz = ZoneInfo(zone)
        winners = [b for b, (_, _, w) in bk.items() if w]
        if len(winners) != 1:
            stats["no single winner"] += 1
            continue
        winner = winners[0]
        day_rows = []
        for r in reports[icao]:
            raw = r.get("rawOb") or ""
            if datetime.fromtimestamp(r["obsTime"], timezone.utc).astimezone(tz).date().isoformat() != day:
                continue
            c, tg = temp_c(raw)
            if c is None:
                continue
            speci = raw.startswith("SPECI") or r.get("metarType") == "SPECI"
            day_rows.append((r["obsTime"], c, tg, speci, raw))
        routine = [x for x in day_rows if not x[3]]
        events.extend(crossing_events(city, day, unit, tz, sorted(day_rows), bk, z))
        if len(routine) < 12:
            stats["too few routine reports"] += 1
            continue
        buckets = {b: rng for b, (rng, _, _) in bk.items()}
        v_rule = whole(max(x[1] for x in routine), unit)
        v_all = whole(max(x[1] for x in day_rows), unit)
        b_rule, b_all = bucket_of(v_rule, buckets), bucket_of(v_all, buckets)
        if b_rule is None or b_all is None:
            stats["value outside the fetched buckets"] += 1
            mismatches.append(f"{city} {day}: rule {v_rule}{unit} / all {v_all}{unit} outside fetched buckets "
                              f"{sorted(buckets)}; settled {winner}")
            continue
        stats["city-days"] += 1
        stats["rule matches"] += b_rule == winner
        stats["all-reports matches"] += b_all == winner
        stats["with SPECI"] += any(x[3] for x in day_rows)
        if b_rule != winner:
            mismatches.append(f"{city} {day}: rule {v_rule}{unit} -> {b_rule}, settled {winner}")
        if b_all != b_rule:
            s = min((x for x in day_rows if x[3] and whole(x[1], unit) > v_rule), key=lambda x: x[0])
            ts = s[0]
            tok_s, tok_r = bk[b_all][1], bk[b_rule][1]

            def price(tok, t):
                k = f"t_{tok}"
                if k not in z.files:
                    return None
                tt, pp = z[k], z[f"p_{tok}"]
                i = np.searchsorted(tt, t, side="right") - 1
                return None if i < 0 else round(float(pp[i]), 3)

            def later_max(tok, t):
                k = f"t_{tok}"
                if k not in z.files:
                    return None
                tt, pp = z[k], z[f"p_{tok}"]
                sel = pp[tt > t]
                return round(float(sel.max()), 3) if sel.size else None
            local = datetime.fromtimestamp(ts, timezone.utc).astimezone(tz)
            path = {lag: (price(tok_s, ts + 60 * lag), price(tok_r, ts + 60 * lag)) for lag in (-10, 5, 30, 120)}
            diff_days.append(dict(city=city, day=day, unit=unit, speci_local=local.strftime("%H:%M"),
                                  speci_c=s[1], speci_tgroup=s[2], routine_max_c=max(x[1] for x in routine),
                                  rule=b_rule, with_speci=b_all, settled=winner,
                                  path=path, speci_bucket_later_max=later_max(tok_s, ts)))
    n = stats["city-days"]
    print(f"\ncity-days {n} (skipped: {stats['no single winner']} no single winner, "
          f"{stats['too few routine reports']} too few reports, "
          f"{stats['value outside the fetched buckets']} value outside the fetched buckets); {stats['with SPECI']} had at least one SPECI")
    print(f"settled bucket = routine-only (the rule): {stats['rule matches']}/{n} "
          f"({100 * stats['rule matches'] / n:.1f}%)")
    print(f"settled bucket = all reports incl. SPECI: {stats['all-reports matches']}/{n} "
          f"({100 * stats['all-reports matches'] / n:.1f}%)")
    print(f"\ncity-days where counting SPECI moves the bucket: {len(diff_days)}")
    for d in diff_days:
        p = d["path"]
        print(f"  {d['city']} {d['day']} SPECI {d['speci_local']} {d['speci_c']}°C "
              f"({'T-group' if d['speci_tgroup'] else 'body, whole °C'}) vs routine max {d['routine_max_c']}°C | "
              f"rule {d['rule']} / with SPECI {d['with_speci']} / settled {d['settled']}")
        print("      YES price SPECI-bucket / rule-bucket at -10m "
              f"{p[-10]}, +5m {p[5]}, +30m {p[30]}, +2h {p[120]}; SPECI bucket max after: "
              f"{d['speci_bucket_later_max']}")
    print(f"\nrule-reading mismatches with the settled bucket ({len(mismatches)}):")
    for m in mismatches[:40]:
        print("  " + m)
    summarise_events(events)
    json.dump(dict(stats=stats, diff_days=diff_days, mismatches=mismatches, events=events),
              open(os.path.join(S, "speci_check.json"), "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
