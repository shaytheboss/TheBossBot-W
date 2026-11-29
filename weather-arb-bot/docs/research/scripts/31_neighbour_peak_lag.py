"""Peak-time comparability of nearby-station neighbours (pre-registered, outcome-free).

Question: for the bot's nearby rule (app/nearby/signal.py: ">=60% of neighbours
>=1 F below their own high => settlement station has probably peaked"), does
each neighbour in app/nearby/stations.py NEARBY reach its daily maximum at about
the same local time as the settlement (target) station?

Method (fixed before looking at any result; no prices / P&L used):
  * Temperature per report: RMK T-group tenths (T0ddd/T1ddd) if present, else
    the whole-degree body group (12/04, M02/M05).
  * Target: routine reports only (rawOb starting with "SPECI" skipped).
    Neighbours: all reports.
  * Local day by city time zone (TZ table of docs/research/scripts/
    04_fetch_minute_prices.py; ICAO -> city from docs/team/adama/stations.json).
  * Peak hour = local clock time (fractional h) of the day's maximum, first
    occurrence when tied (primary). Sensitivity: midpoint of first and last
    tied occurrence ("tie-mid"), reported only as flips.
  * Per (target, neighbour): days where both have >=12 reports;
    lag = neighbour peak - target peak (h; negative = neighbour peaks earlier).
    KEEP if |median lag| <= 1.0 h AND share of days with |lag| <= 1.5 h >= 50%.

Usage:
  <python with numpy> -I peak_lag.py <REPO_ROOT> <SCRATCH>
    (here: scratchpad/botvenv/bin/python; system python3 lacks numpy)
    REPO_ROOT = .../TheBossBot-W/weather-arb-bot
    SCRATCH   = folder holding metar_nov/<ICAO>.json (targets) and
                metar_nb/<ICAO>.json (neighbours), as fetched from
                aviationweather.gov (fields obsTime, metarType, rawOb).
Writes <SCRATCH>/adama/peak_lag.json and prints the table + KEEP dict.
"""
import json, os, re, sys
from collections import defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import numpy as np

REPO, S = sys.argv[1], sys.argv[2]
MIN_REPORTS, MAX_MED, WIN, MIN_SHARE = 12, 1.0, 1.5, 0.50

TZ = {'amsterdam':'Europe/Amsterdam','ankara':'Europe/Istanbul','atlanta':'America/New_York','austin':'America/Chicago',
 'beijing':'Asia/Shanghai','buenos-aires':'America/Argentina/Buenos_Aires','busan':'Asia/Seoul','cape-town':'Africa/Johannesburg',
 'chengdu':'Asia/Shanghai','chicago':'America/Chicago','chongqing':'Asia/Shanghai','dallas':'America/Chicago','denver':'America/Denver',
 'guangzhou':'Asia/Shanghai','helsinki':'Europe/Helsinki','hong-kong':'Asia/Hong_Kong','houston':'America/Chicago','istanbul':'Europe/Istanbul',
 'jeddah':'Asia/Riyadh','karachi':'Asia/Karachi','kuala-lumpur':'Asia/Kuala_Lumpur','london':'Europe/London','los-angeles':'America/Los_Angeles',
 'lucknow':'Asia/Kolkata','madrid':'Europe/Madrid','manila':'Asia/Manila','mexico-city':'America/Mexico_City','miami':'America/New_York',
 'milan':'Europe/Rome','moscow':'Europe/Moscow','munich':'Europe/Berlin','nyc':'America/New_York','panama-city':'America/Panama','paris':'Europe/Paris',
 'qingdao':'Asia/Shanghai','san-francisco':'America/Los_Angeles','sao-paulo':'America/Sao_Paulo','seattle':'America/Los_Angeles','seoul':'Asia/Seoul',
 'shanghai':'Asia/Shanghai','shenzhen':'Asia/Shanghai','singapore':'Asia/Singapore','taipei':'Asia/Taipei','tel-aviv':'Asia/Jerusalem',
 'tokyo':'Asia/Tokyo','toronto':'America/Toronto','warsaw':'Europe/Warsaw','wellington':'Pacific/Auckland','wuhan':'Asia/Shanghai'}
SLUG = {'New York': 'nyc'}  # stations.json city name -> TZ key where not a plain slug


def slug(city):
    if city in SLUG:
        return SLUG[city]
    s = city.lower().replace(' ', '-')
    return s.replace('ã', 'a')


def nearby_table():
    """Parse NEARBY from app/nearby/stations.py as text (no import of app code)."""
    body = open(os.path.join(REPO, 'app/nearby/stations.py')).read().split('NEARBY:')[1].split('def neighbours')[0]
    out, cur = {}, None
    for line in body.splitlines():
        m = re.match(r'\s+"([A-Z0-9]{4})": \(', line)
        if m:
            cur = m.group(1); out[cur] = []; continue
        m = re.match(r'\s+\("([A-Z0-9]{4})"', line)
        if m and cur:
            out[cur].append(m.group(1))
    return out


TGRP = re.compile(r'\bT([01])(\d{3})[01]\d{3}\b|\bT([01])(\d{3})\b')
BODY = re.compile(r'(?<=\s)(M?\d{2})/(M?\d{2}|/{0,2})(?=\s|$)')


def temp_c(raw):
    body, _, rmk = raw.partition(' RMK ')
    m = TGRP.search(rmk) if rmk else None
    if m:
        sgn, val = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        return (-1 if sgn == '1' else 1) * int(val) / 10.0
    m = BODY.search(body)
    if not m:
        return None
    t = m.group(1)
    return -int(t[1:]) if t.startswith('M') else int(t)


def daily_peaks(path, tz, routine_only):
    """{local_date: (n_reports, first_peak_h, mid_peak_h)}"""
    rows = json.load(open(path))
    byday = defaultdict(list)
    for r in rows:
        raw = r.get('rawOb') or ''
        if routine_only and (raw.startswith('SPECI') or r.get('metarType') == 'SPECI'):
            continue
        t = temp_c(raw)
        if t is None:
            continue
        lt = datetime.fromtimestamp(r['obsTime'], timezone.utc).astimezone(tz)
        byday[lt.date()].append((lt.hour + lt.minute / 60.0, t))
    out = {}
    for d, obs in byday.items():
        obs.sort()
        mx = max(t for _, t in obs)
        hits = [h for h, t in obs if t == mx]
        out[d] = (len(obs), hits[0], (hits[0] + hits[-1]) / 2.0)
    return out


def verdict(lags):
    lags = np.asarray(lags)
    med = float(np.median(lags)); share = float(np.mean(np.abs(lags) <= WIN))
    return med, share, (abs(med) <= MAX_MED and share >= MIN_SHARE)


def main():
    st = json.load(open(os.path.join(REPO, 'docs/team/adama/stations.json')))
    icao_city = {v['icao']: c for c, v in st.items()}
    phys = {v['icao']: {n['icao']: n for n in (v.get('neighbours') or [])} for v in st.values()}
    res, keep = {}, {}
    for tgt, nbs in nearby_table().items():
        city = icao_city.get(tgt)
        tz = ZoneInfo(TZ[slug(city)])
        tp = os.path.join(S, 'metar_nov', tgt + '.json')
        if not os.path.exists(tp):
            print(f'{tgt}: no target data'); continue
        T = daily_peaks(tp, tz, routine_only=True)
        tpk = [v[1] for v in T.values() if v[0] >= MIN_REPORTS]
        res[tgt] = {'city': city, 'target_median_peak_h': float(np.median(tpk)), 'nb': {}}
        keep[tgt] = []
        for nb in nbs:
            npth = os.path.join(S, 'metar_nb', nb + '.json')
            if not os.path.exists(npth):
                res[tgt]['nb'][nb] = {'status': 'NO DATA'}; continue
            N = daily_peaks(npth, tz, routine_only=False)
            days = sorted(d for d in T if d in N and T[d][0] >= MIN_REPORTS and N[d][0] >= MIN_REPORTS)
            if len(days) < 5:
                res[tgt]['nb'][nb] = {'status': 'TOO FEW DAYS', 'n': len(days)}; continue
            lag1 = [N[d][1] - T[d][1] for d in days]
            lag2 = [N[d][2] - T[d][2] for d in days]
            med, share, ok = verdict(lag1)
            med2, share2, ok2 = verdict(lag2)
            p = phys.get(tgt, {}).get(nb, {})
            res[tgt]['nb'][nb] = {
                'n': len(days), 'median_lag_h': round(med, 2), 'share_1p5h': round(share, 3),
                'status': 'KEEP' if ok else 'DROP',
                'tiemid_median_h': round(med2, 2), 'tiemid_share': round(share2, 3),
                'tiemid_status': 'KEEP' if ok2 else 'DROP',
                'nb_median_peak_h': round(float(np.median([N[d][1] for d in days])), 2),
                'd_elev': p.get('d_elev'), 'd_sea_km': p.get('d_sea_km'), 'km': p.get('km'),
            }
            if ok:
                keep[tgt].append(nb)
    json.dump({'results': res, 'KEEP': keep}, open(os.path.join(S, 'adama', 'peak_lag.json'), 'w'), indent=1, default=str)
    for tgt, r in res.items():
        print(f"\n{r['city']} ({tgt})  target median peak {r['target_median_peak_h']:.1f} h local")
        for nb, x in r['nb'].items():
            if 'median_lag_h' not in x:
                print(f'  {nb}: {x["status"]}'); continue
            flip = '' if x['status'] == x['tiemid_status'] else f"  [tie-mid: {x['tiemid_status']} {x['tiemid_median_h']:+.2f}/{x['tiemid_share']:.0%}]"
            print(f"  {nb}: n={x['n']:2d} med={x['median_lag_h']:+.2f} share={x['share_1p5h']:.0%} {x['status']}"
                  f"  nbpeak={x['nb_median_peak_h']:.1f} dE={x['d_elev']} dS={x['d_sea_km']}{flip}")
    print('\nKEEP =', json.dumps(keep))


if __name__ == '__main__':
    main()
