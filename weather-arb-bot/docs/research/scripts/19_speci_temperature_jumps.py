"""Adama: temperature change of each SPECI versus the previous report, per
station (finds "temperature jumped 2 degC" SPECI practice, e.g. MMMX, FACT).

    python -I 19_speci_temperature_jumps.py <DATA>/metar_nov/<ICAO>.json
"""
import json, sys, re, collections, datetime as dt
data = json.load(open(sys.argv[1]))
def t(r):
    v = r['obsTime']
    if isinstance(v, (int, float)): return dt.datetime.fromtimestamp(v, dt.timezone.utc)
    return dt.datetime.fromisoformat(str(v).replace('Z', '+00:00'))
def temp(r):
    m = re.search(r' (M?\d{2})/(M?\d{2})? ', r['rawOb'])
    return None if not m else int(m.group(1).replace('M', '-'))
last = None; c = collections.Counter()
for r in sorted(data, key=t):
    tv = temp(r)
    if r['metarType'] == 'SPECI' and last is not None and tv is not None:
        c[tv - last] += 1
    if tv is not None: last = tv
print('SPECI temp minus previous report temp:', sorted(c.items()))
