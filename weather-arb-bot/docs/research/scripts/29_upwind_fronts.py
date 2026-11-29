"""Idea A: does a cold front seen at an upwind station (60–200 km, W–N) warn
before the market prices it? (R-2026-11-29h)

Front passage (pre-registered): at a report, the temperature is ≥3°C below the
highest of the previous 2 h and the wind blows from 270–30° at ≥5 kt. First such
report of the local day per station.

Event: for a settlement city and its local day, the earliest upwind passage
between 05:00 and 15:00 local that comes BEFORE any passage at the settlement
station itself. At that moment + 5 min (a person reacting):
  v       the settlement station's routine max so far (the rules' reading);
  hold    the bucket holding v — after a front the day's high should stay there;
  above   all buckets above v.
Reported: hold's YES mid vs how often it won; the sum of the above-buckets'
mids vs how often one of them won; profit of buying YES on hold at the mid − 2¢.

Upwind stations were picked systematically (stationinfo: 60–200 km, bearing
270–30°, a METAR in the last 6 h, ≤3 nearest to 150 km) — <DATA>/metar_up/picked.json.

    python -I 29_upwind_fronts.py <DATA>
"""
import json
import os
import statistics as st
import sys
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np

S = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "team", "mispar"))
from importlib import import_module  # noqa: E402

from stats_toolkit import clustered_mean, wilson_ci  # noqa: E402

s16 = import_module("16_speci_settlement_check")
CITY, temp_c, whole, parse_bucket = s16.CITY, s16.temp_c, s16.whole, s16.parse_bucket
BY_ICAO = {v[0]: k for k, v in CITY.items()}


def reports(icao):
    for folder in ("metar_up", "metar_nb", "metar_nov"):
        p = os.path.join(S, folder, f"{icao}.json")
        if os.path.exists(p):
            out = []
            for x in json.load(open(p)):
                raw = x.get("rawOb") or ""
                c, _ = temp_c(raw)
                if c is None:
                    continue
                wd = x.get("wdir")
                wd = wd if isinstance(wd, (int, float)) else None
                out.append((x["obsTime"], c, wd, x.get("wspd") or 0,
                            raw.startswith("SPECI") or x.get("metarType") == "SPECI"))
            return sorted(out)
    return []


def passages(rows, tz):
    """First front passage per local day: {date: obsTime}."""
    out = {}
    for i, (t, c, wd, ws, _) in enumerate(rows):
        prev = [pc for pt, pc, *_ in rows[:i] if t - 7200 <= pt < t]
        if not prev or c - max(prev) > -3 or wd is None or ws < 5 or not (wd >= 270 or wd <= 30):
            continue
        d = datetime.fromtimestamp(t, tz).date().isoformat()
        out.setdefault(d, t)
    return out


def main():
    picked = json.load(open(os.path.join(S, "metar_up", "picked.json")))
    meta = json.load(open(os.path.join(S, "ph", "ph_meta.json")))
    z = np.load(os.path.join(S, "ph", "ph_series.npz"))
    markets = defaultdict(dict)
    for m in meta:
        markets[(m["city"], m["day"])][m["bucket"]] = (parse_bucket(m["bucket"]), m["token"], m["yes_won"])

    def mid_at(tok, t):
        k = f"t_{tok}"
        if k not in z.files:
            return None
        tt, pp = z[k], z[f"p_{tok}"]
        i = np.searchsorted(tt, t, side="right") - 1
        return None if i < 0 or t - tt[i] > 3600 else float(pp[i])

    events = []
    for target, ups in picked.items():
        city = BY_ICAO.get(target)
        if not city or not ups:
            continue
        _, zone, unit = CITY[city]
        tz = ZoneInfo(zone)
        own = reports(target)
        own_pass = passages(own, tz)
        up_pass = defaultdict(list)
        for icao, km, brg in ups:
            for d, t in passages(reports(icao), tz).items():
                up_pass[d].append((t, icao, km))
        for d, lst in up_pass.items():
            bk = markets.get((city, d))
            if not bk:
                continue
            t_up, icao, km = min(lst)
            h = datetime.fromtimestamp(t_up, tz).hour
            if not 5 <= h < 15 or (d in own_pass and own_pass[d] <= t_up):
                continue
            t = t_up + 300
            known = [c for ot, c, _, _, sp in own if ot + 300 <= t and not sp
                     and datetime.fromtimestamp(ot, tz).date().isoformat() == d]
            if not known:
                continue
            v = whole(max(known), unit)
            hold = next((b for b, ((lo, hi), _, _) in bk.items() if lo <= v <= hi), None)
            above = [b for b, ((lo, hi), _, _) in bk.items() if lo > v]
            if hold is None:
                continue
            m_hold = mid_at(bk[hold][1], t)
            m_above = [mid_at(bk[b][1], t) for b in above]
            if m_hold is None or any(x is None for x in m_above):
                continue
            lead = (own_pass[d] - t_up) / 3600 if d in own_pass else None
            events.append(dict(city=city, day=d, up=icao, km=km, hour=h, lead_h=lead, v=v, hold=hold,
                               won_hold=bool(bk[hold][2]), mid_hold=m_hold,
                               above_sum=sum(m_above), won_above=any(bk[b][2] for b in above)))
    print(f"{len(events)} upwind-front events (05–15 local, before the settlement station's own passage)")
    for e in sorted(events, key=lambda e: (e["city"], e["day"])):
        lead = "no passage at the station" if e["lead_h"] is None else f"station passage {e['lead_h']:.1f} h later"
        print(f"  {e['city']:12} {e['day']} {e['up']} {e['km']} km at {e['hour']:02d}h, {lead}; hold {e['hold']} "
              f"mid {e['mid_hold']:.2f} won {e['won_hold']}; above Σ{e['above_sum']:.2f} won {e['won_above']}")
    if events:
        k = sum(e["won_hold"] for e in events)
        lo, hi = wilson_ci(k, len(events))
        r = clustered_mean([(1.0 if e["won_hold"] else 0.0) - e["mid_hold"] - 0.02 for e in events],
                           [e["day"] for e in events])
        print(f"hold bucket: won {k}/{len(events)} ({100 * k / len(events):.0f}%, CI {100 * lo:.0f}-{100 * hi:.0f}) "
              f"vs mean mid {st.mean(e['mid_hold'] for e in events):.2f}; YES at mid − 2¢: {100 * r['mean']:+.1f}¢ (t {r['t']:.2f})")
        ka = sum(e["won_above"] for e in events)
        print(f"buckets above the max: one of them won {ka}/{len(events)} vs their summed mid "
              f"{st.mean(e['above_sum'] for e in events):.2f}")
    json.dump(events, open(os.path.join(S, "upwind_events.json"), "w"))


if __name__ == "__main__":
    main()
