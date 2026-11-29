"""Does the market reprice when the airport sensor crosses, or when the report is issued? (R-2026-11-29i)

`32_` showed that in all 48 cities the dead bucket is repriced before
aviationweather publishes the killing report — even in Mexico City, where that
takes 16 minutes. So whoever is fast is not reading aviationweather faster; they
either see the temperature before the METAR (live sensor data) or anticipate it
from the trend. The US has a free archive of the airport sensor's one-minute
readings (IEM `asos1min`, whole °F), which tells the two apart:

for every US bucket a routine METAR killed (2–26 Nov), with its YES mid still
≥ 10¢ 30 minutes before the observation (a genuinely open question), find
  O     the killing report's observation time;
  S     the first one-minute reading above the bucket's top since the previous
        routine report (the moment live sensor data would show it);
  M     the first minute the bucket's YES mid fell below 5¢;
and compare. M well before S = the market anticipated (trend); M a few minutes
after S and before O = someone reads the sensor live; M after O = the report.
Also the YES mid one minute after S: what a live one-minute feed would still find.

Needs `<DATA>/metar_rcpt/` (`30_`/`32_`) and `<DATA>/ph/` (`04_`); fetches
`<DATA>/asos1min/<STN>.csv` once (11 requests).

    python -I 34_one_minute_sensor_vs_market.py <DATA>
"""
import csv
import io
import json
import os
import statistics as st
import sys
from collections import defaultdict
from datetime import datetime, timezone
from importlib import import_module
from zoneinfo import ZoneInfo

import httpx
import numpy as np

S = sys.argv[1]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
m16 = import_module("16_speci_settlement_check")
CITY, temp_c, whole, parse_bucket = m16.CITY, m16.temp_c, m16.whole, m16.parse_bucket
US = {c: v for c, v in CITY.items() if v[2] == "F"}


def one_minute(cl, icao):
    path = os.path.join(S, "asos1min", f"{icao}.csv")
    if not os.path.exists(path):
        parts = []
        for d0 in range(1, 28, 3):                # 3-day requests: a month in one request is dropped by the server
            for attempt in range(4):
                try:
                    r = cl.get("https://mesonet.agron.iastate.edu/cgi-bin/request/asos1min.py",
                               params={"station": icao[1:], "vars": "tmpf", "sts": f"2026-11-{d0:02d}T00:00Z",
                                       "ets": f"2026-11-{min(d0 + 3, 28):02d}T00:00Z", "sample": "1min",
                                       "what": "download", "delim": "comma"}, timeout=120)
                    r.raise_for_status()
                    break
                except httpx.HTTPError:
                    if attempt == 3:
                        raise
            lines = r.text.splitlines()
            parts += lines if not parts else lines[1:]
        open(path, "w").write("\n".join(parts) + "\n")
    out = {}
    for row in csv.DictReader(io.StringIO(open(path).read())):
        try:
            t = datetime.strptime(row["valid(UTC)"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp()
            out[int(t)] = float(row["tmpf"])
        except (ValueError, KeyError, TypeError):
            continue
    return out


def main():
    os.makedirs(os.path.join(S, "asos1min"), exist_ok=True)
    meta = json.load(open(os.path.join(S, "ph", "ph_meta.json")))
    z = np.load(os.path.join(S, "ph", "ph_series.npz"))
    markets = defaultdict(dict)
    for m in meta:
        if m["city"] in US:
            markets[(m["city"], m["day"])][m["bucket"]] = (parse_bucket(m["bucket"]), m["token"])

    def mid(tok, t):
        k = f"t_{tok}"
        if k not in z.files:
            return None
        tt, pp = z[k], z[f"p_{tok}"]
        i = np.searchsorted(tt, t, side="right") - 1
        return None if i < 0 else float(pp[i])

    def first_below(tok, t0, t1, level=0.05):
        k = f"t_{tok}"
        if k not in z.files:
            return None
        tt, pp = z[k], z[f"p_{tok}"]
        for t, p in zip(tt, pp):
            if t0 <= t <= t1 and p < level:
                return float(t)
        return None

    ev, uncond = [], []
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}) as cl:
        for (city, day), bk in sorted(markets.items()):
            icao, zone, unit = US[city]
            tz = ZoneInfo(zone)
            reps = json.load(open(os.path.join(S, "metar_rcpt", f"{icao}.json")))
            sensor = one_minute(cl, icao)
            rows = []
            for x in reps:
                raw = x.get("rawOb") or ""
                if raw.startswith("SPECI") or x.get("metarType") == "SPECI":
                    continue
                if datetime.fromtimestamp(x["obsTime"], timezone.utc).astimezone(tz).date().isoformat() != day:
                    continue
                c, _ = temp_c(raw)
                if c is not None:
                    rows.append((x["obsTime"], whole(c, unit)))
            rows.sort()
            prev_v, prev_t = -999, None
            for ot, v in rows:
                if v > prev_v:
                    for b, ((lo, hi), tok) in bk.items():
                        if hi < 10 ** 6 and prev_v <= hi < v and prev_t is not None:
                            p30 = mid(tok, ot - 1800)
                            if p30 is None or p30 < 0.10:
                                continue
                            s_t = next((t for t in range(int(prev_t) + 60, int(ot) + 60, 60)
                                        if sensor.get(t - t % 60, -999) > hi), None)
                            m_t = first_below(tok, ot - 3600, ot + 3600)
                            ev.append(dict(city=city, day=day, bucket=b, O=ot, S=s_t, M=m_t, p30=p30,
                                           p_s1=mid(tok, s_t + 60) if s_t else None, p_o=mid(tok, ot)))
                    prev_v = v
                prev_t = ot
            # Unconditional (no look at the outcome): every first sensor reading above a live bucket's top.
            if not rows:
                continue
            day_max = max(v for _, v in rows)
            t_day0 = datetime.fromisoformat(day).replace(tzinfo=tz).timestamp()
            for b, ((lo, hi), tok) in bk.items():
                if hi >= 10 ** 6:
                    continue
                for margin in (0, 1):
                    for t in range(int(t_day0) + 6 * 3600, int(t_day0) + 86400, 60):
                        if sensor.get(t, -999) > hi + margin:
                            rm = max((v for ot, v in rows if ot <= t), default=-999)
                            p1 = mid(tok, t + 60)
                            if rm <= hi and p1 is not None and p1 >= 0.02:
                                nxt = min((ot for ot, _ in rows if ot > t), default=None)
                                uncond.append(dict(margin=margin, dead=day_max > hi, p1=p1, p5=mid(tok, t + 300),
                                                   p10=mid(tok, t + 600), city=city, day=day, t=t, bucket=b,
                                                   to_next=(nxt - t) / 60 if nxt else None))
                            break
    print("\nUNCONDITIONAL — first one-minute reading above a bucket's top while the reports still allow it "
          "(YES ≥ 2¢), 06:00–24:00 local:")
    for margin in (0, 1):
        u = [e for e in uncond if e["margin"] == margin]
        if not u:
            continue
        dead = np.mean([e["dead"] for e in u])
        imp = np.mean([1 - e["p1"] for e in u])
        print(f"  margin {margin}°F: {len(u)} crossings; bucket dead by the day's routine max in {dead:.1%}; "
              f"NO priced {imp:.3f} at +1 min → {100 * (dead - imp):+.1f}¢/share at the mid (live 1-min feed assumed)")
        for lo_p, hi_p in ((0.02, 0.10), (0.10, 0.30), (0.30, 1.01)):
            s = [e for e in u if lo_p <= e["p1"] < hi_p]
            if s:
                print(f"    YES {lo_p:.2f}–{hi_p:.2f} at +1 min: n={len(s):4}  dead {np.mean([e['dead'] for e in s]):.1%}  "
                      f"edge {100 * (np.mean([e['dead'] for e in s]) - np.mean([1 - e['p1'] for e in s])):+.1f}¢")
    json.dump(uncond, open(os.path.join(S, "sensor_crossings.json"), "w"))
    print()
    print(f"{len(ev)} US dead-bucket events with YES ≥ 10¢ 30 min before the report "
          f"({len({(e['city'], e['day']) for e in ev})} city-days)")
    have = [e for e in ev if e["S"] and e["M"]]
    print(f"  with a sensor crossing before the report and a repricing within ±1 h: {len(have)}; "
          f"no sensor crossing seen: {sum(1 for e in ev if not e['S'])}; never below 5¢ within 1 h: "
          f"{sum(1 for e in ev if not e['M'])}")

    def q(xs):
        xs = sorted(xs)
        return (f"median {st.median(xs):+.1f}, quartiles {xs[len(xs) // 4]:+.1f} / {xs[3 * len(xs) // 4]:+.1f} min"
                if xs else "-")
    print("  sensor crossing S − O:", q([(e["S"] - e["O"]) / 60 for e in have]))
    print("  repricing M − O:      ", q([(e["M"] - e["O"]) / 60 for e in have]))
    print("  repricing M − S:      ", q([(e["M"] - e["S"]) / 60 for e in have]))
    for lo, hi, name in ((-999, -5, "market ≥5 min before the sensor"), (-5, 0, "0–5 min before the sensor"),
                         (0, 5, "0–5 min after the sensor"), (5, 999, "≥5 min after the sensor")):
        sub = [e for e in have if lo <= (e["M"] - e["S"]) / 60 < hi]
        after_o = sum(1 for e in sub if e["M"] >= e["O"])
        print(f"    {name:34}: {len(sub):4}  (of which repriced after O: {after_o})")
    ps = [e["p_s1"] for e in have if e["p_s1"] is not None]
    po = [e["p_o"] for e in have if e["p_o"] is not None]
    print(f"  YES mid 1 min after the sensor crossing: mean {np.mean(ps):.3f}, ≥5¢ in "
          f"{sum(p >= 0.05 for p in ps)}/{len(ps)} (what a live one-minute feed would still find)")
    print(f"  YES mid at the observation time O:      mean {np.mean(po):.3f}, ≥5¢ in {sum(p >= 0.05 for p in po)}/{len(po)}")
    by = defaultdict(list)
    for e in have:
        by[e["city"]].append(e)
    for city, es in sorted(by.items()):
        print(f"    {city:14} n={len(es):3}  M−S median {st.median([(e['M'] - e['S']) / 60 for e in es]):+5.1f} min  "
              f"S−O median {st.median([(e['S'] - e['O']) / 60 for e in es]):+5.1f}  "
              f"YES 1 min after S {np.mean([e['p_s1'] for e in es if e['p_s1'] is not None]):.2f}")


if __name__ == "__main__":
    main()
