"""Adama: SPECI count per station in the November METARs (R-2026-11-28d).

    python -I 18_speci_counts_by_station.py <DATA>/metar_nov
"""
import json, sys, os, collections
d = sys.argv[1]
rows = []
for f in sorted(os.listdir(d)):
    if not f.endswith('.json'): continue
    data = json.load(open(os.path.join(d, f)))
    c = collections.Counter(str(r.get('metarType')) for r in data)
    rows.append((c.get('SPECI', 0), f[:-5], len(data), dict(c)))
rows.sort(reverse=True)
for r in rows: print(r[1], 'SPECI', r[0], 'total', r[2])
