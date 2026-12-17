"""Windy open-data weather stations near each Polymarket settlement airport (R-2026-12-17c).

The owner (17.12) wants, for every settlement airport, the nearest Windy stations
in a setting like the airport's (not inside a dense city), to watch next to the
official report. Source: Windy Stations API v2 (stations.windy.com/api-reference,
"Open data stations"). Only stations whose owners publish them under an open
licence are served. History is the last 7 days.

The API key is NOT in this file: either the environment's network secret for
stations.windy.com (header `windy-api-key`, added by the proxy) or, for a one-off
run, a file named in WINDY_API_KEY_FILE (never committed).

    python -I 53_windy_stations_near_airports.py catalogue <DATA>               # all open stations, paged
    python -I 53_windy_stations_near_airports.py near <DATA> <AIRPORTS.json> 25  # candidates ≤ 25 km
    python -I 53_windy_stations_near_airports.py obs <DATA> 15 [1]               # 7 days of readings, ≤ 15 km (1 = online only)
    python -I 53_windy_stations_near_airports.py metars <DATA> <AIRPORTS.json>   # the airports' own reports
    python -I 53_windy_stations_near_airports.py compare <DATA> <AIRPORTS.json> <CITIES.json>

`compare` scores each station against its airport's routine METARs (T-group,
0.1 °C) at the report minute (nearest reading within ±5 min):
- the median offset;
- the residual sd, all hours and 10:00–17:00 local;
- the reporting interval;
- the elevation difference and the sensor height.
"""
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np

API = "https://stations.windy.com/pws/v2/opendata/station"
UA = {"User-Agent": "research-script (weather study)", "Accept": "application/json"}


def _headers():
    """The key normally comes from the environment's network secrets (the proxy adds it). For a one-off
    run it can instead be read from a file named in WINDY_API_KEY_FILE — never commit that file."""
    h = dict(UA)
    p = os.environ.get("WINDY_API_KEY_FILE")
    if p and os.path.exists(p):
        h["windy-api-key"] = open(p).read().strip()
    return h


def _get_json(url):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=_headers()), timeout=60) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "code", None)
            if code in (401, 403, 404):
                raise
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"failed: {url}")


def catalogue(data):
    os.makedirs(data, exist_ok=True)
    out, page = [], 0
    while True:
        j = _get_json(f"{API}?page={page}")
        out += j.get("data", [])
        pg = j.get("pagination", {})
        print(f"  page {page}/{pg.get('totalPages')}: {len(out)} stations", flush=True)
        if page >= int(pg.get("totalPages", 0)):
            break
        page += 1
        time.sleep(1)
    json.dump(out, open(os.path.join(data, "windy_catalogue.json"), "w"))


def dist_km(la1, lo1, la2, lo2):
    return 111.2 * math.hypot(la2 - la1, (lo2 - lo1) * math.cos(math.radians(la1)))


def near(data, airports_path, radius="25"):
    cat = json.load(open(os.path.join(data, "windy_catalogue.json")))
    ap = json.load(open(airports_path))
    rows = []
    for icao, (la, lo, el) in sorted(ap.items()):
        for s in cat:
            if s.get("lat") is None or s.get("lon") is None:
                continue
            dk = dist_km(la, lo, s["lat"], s["lon"])
            if dk <= float(radius):
                rows.append(dict(icao=icao, id=s["id"], name=s.get("name", ""), dist_km=round(dk, 2),
                                 elev_m=s.get("elev_m"), dz=None if s.get("elev_m") is None else round(s["elev_m"] - el),
                                 agl_temp=s.get("agl_temp"), type=s.get("station_type", ""),
                                 online=s.get("is_online"), last=s.get("last_observation_time")))
    json.dump(rows, open(os.path.join(data, "windy_near.json"), "w"), indent=1)
    by = {}
    for r in rows:
        by.setdefault(r["icao"], []).append(r)
    for icao in sorted(ap):
        v = sorted(by.get(icao, []), key=lambda r: r["dist_km"])
        print(f"{icao}: {len(v)} open stations ≤ {radius} km; nearest: " +
              "; ".join(f"{r['name'][:22]} {r['dist_km']} km dz {r['dz']}" for r in v[:3]))


def obs(data, radius="15", online_only="0"):
    rows = [r for r in json.load(open(os.path.join(data, "windy_near.json"))) if r["dist_km"] <= float(radius)
            and (online_only != "1" or r.get("online"))]
    os.makedirs(os.path.join(data, "obs"), exist_ok=True)
    since = int(time.time()) - 7 * 86400 + 600
    for r in rows:
        p = os.path.join(data, "obs", f"{r['id']}.json")
        if os.path.exists(p):
            continue
        try:
            j = _get_json(f"{API}/{urllib.parse.quote(r['id'])}/observation?fromTs={since}")
        except Exception as e:  # noqa: BLE001
            print(f"  {r['id']}: {e}")
            continue
        j["_fetched"] = int(time.time())
        json.dump(j, open(p, "w"))
        n = len((j.get("data") or {}).get("ts") or [])
        print(f"  {r['icao']} {r['id']} {r['name'][:24]}: {n} readings", flush=True)
        time.sleep(1)


def metars(data, airports_path):
    ap = sorted(json.load(open(airports_path)))
    out, now = {}, int(time.time())
    for icao in ap:                       # 48 h per request: a whole week in one call is capped
        recs = {}
        for back in range(0, 8 * 86400, 2 * 86400):
            end = datetime.fromtimestamp(now - back, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            url = f"https://aviationweather.gov/api/data/metar?ids={icao}&format=json&hours=48&date={end}"
            for attempt in range(5):
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                        for x in json.loads(r.read() or b"[]"):
                            recs[(x["obsTime"], x.get("rawOb"))] = {k: x.get(k) for k in
                                                                    ("obsTime", "rawOb", "metarType")}
                    break
                except Exception:  # noqa: BLE001 — 502/504 from the gateway: wait and retry
                    time.sleep(15 * (attempt + 1))
            time.sleep(0.3)
        out[icao] = sorted(recs.values(), key=lambda x: x["obsTime"])
    json.dump(out, open(os.path.join(data, "metars_7d.json"), "w"))
    print({k: len(v) for k, v in out.items()})


def _tgroup_c(raw):
    import re
    m = re.search(r"\sT([01])(\d{3})([01])(\d{3})", raw or "")
    if m:
        return (-1 if m.group(1) == "1" else 1) * int(m.group(2)) / 10
    m = re.search(r"\s(M?\d{2})/(M?\d{2})?\s", raw or "")
    if m:
        v = m.group(1)
        return -int(v[1:]) if v.startswith("M") else int(v)
    return None


def compare(data, airports_path, cities_path):
    ap = json.load(open(airports_path))
    tz_of = {v[0]: v[1] for v in json.load(open(cities_path)).values()}
    near_rows = {r["id"]: r for r in json.load(open(os.path.join(data, "windy_near.json")))}
    mets = json.load(open(os.path.join(data, "metars_7d.json")))
    res = []
    for f in sorted(os.listdir(os.path.join(data, "obs"))):
        j = json.load(open(os.path.join(data, "obs", f)))
        sid = f[:-5]
        r = near_rows.get(sid)
        d = j.get("data") or {}
        ts, temp = d.get("ts") or [], d.get("temp") or []
        if not r or len(ts) < 50:
            continue
        ts = np.array(ts, dtype=float) / 1000
        tc = np.array([np.nan if v is None else v - 273.15 for v in temp])
        icao = r["icao"]
        tz = ZoneInfo(tz_of.get(icao, "UTC"))
        diffs, day_diffs = [], []
        for x in mets.get(icao, []):
            if (x.get("metarType") == "SPECI") or (x.get("rawOb") or "").startswith("SPECI"):
                continue
            a = _tgroup_c(x.get("rawOb"))
            if a is None:
                continue
            i = int(np.argmin(np.abs(ts - x["obsTime"]))) if len(ts) else -1
            if i < 0 or abs(ts[i] - x["obsTime"]) > 300 or not np.isfinite(tc[i]):
                continue
            diffs.append(tc[i] - a)
            if 10 <= datetime.fromtimestamp(x["obsTime"], tz).hour < 17:
                day_diffs.append(tc[i] - a)
        if len(diffs) < 20:
            continue
        v, dv = np.array(diffs), np.array(day_diffs)
        off = float(np.median(v))
        step = float(np.median(np.diff(np.sort(ts)))) / 60 if len(ts) > 2 else float("nan")
        res.append(dict(icao=icao, id=sid, name=r["name"], dist_km=r["dist_km"], dz=r["dz"], agl=r["agl_temp"],
                        type=r["type"], n=len(v), off=round(off, 2), sd=round(float(np.std(v - off)), 2),
                        sd_day=round(float(np.std(dv - np.median(dv))), 2) if len(dv) >= 10 else None,
                        off_day=round(float(np.median(dv)), 2) if len(dv) >= 10 else None,
                        every_min=round(step, 1), age_min=round((j["_fetched"] - ts.max()) / 60, 1)))
    json.dump(res, open(os.path.join(data, "windy_scored.json"), "w"), indent=1)
    for icao in sorted(ap):
        v = sorted([x for x in res if x["icao"] == icao], key=lambda x: (x["sd_day"] is None, x["sd_day"] or 9))
        print(f"{icao}: {len(v)} scored")
        for x in v[:5]:
            print(f"   {x['name'][:26]:26} {x['dist_km']:5.1f} km dz {x['dz']} agl {x['agl']} every {x['every_min']} min "
                  f"| n{x['n']:3} offset {x['off']:+.2f} sd {x['sd']:.2f} | day offset {x['off_day']} sd {x['sd_day']}")


def recheck(data, baseline_path, cities_path):
    """Weekly re-check of the watch-list (R-2026-12-17c): the last 7 days of each listed station against its
    field's METARs, 10:00–17:00 local, with the WEEK-1 OFFSET FIXED. A station is kept if the error around the
    fixed offset (rms) is ≤ 0.9 °C and its offset has not moved more than 0.5 °C; tier A if the rms is ≤ 0.5."""
    from datetime import timedelta
    base = json.load(open(baseline_path))
    tz_of = {v[0]: v[1] for v in json.load(open(cities_path)).values()}
    os.makedirs(os.path.join(data, "obs"), exist_ok=True)
    since = int(time.time()) - 7 * 86400 + 600
    mets, now = {}, datetime.now(timezone.utc)
    for icao in sorted({b["icao"] for b in base}):
        recs = {}
        for back in (0, 2, 4, 6):
            end = (now - timedelta(days=back)).strftime("%Y-%m-%dT%H:%M:%SZ")
            url = f"https://aviationweather.gov/api/data/metar?ids={icao}&format=json&hours=48&date={end}"
            for attempt in range(5):
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                        for x in json.loads(r.read() or b"[]"):
                            recs[(x["obsTime"], x.get("rawOb"))] = x
                    break
                except Exception:  # noqa: BLE001
                    time.sleep(15 * (attempt + 1))
            time.sleep(0.3)
        mets[icao] = list(recs.values())
    rows = []
    for b in base:
        try:
            j = _get_json(f"{API}/{urllib.parse.quote(b['id'])}/observation?fromTs={since}")
        except Exception as e:  # noqa: BLE001
            rows.append(dict(b, status=f"fetch failed: {e}"))
            continue
        time.sleep(1)
        d = j.get("data") or {}
        ts = np.array(d.get("ts") or [], dtype=float) / 1000
        tc = np.array([np.nan if v is None else v - 273.15 for v in (d.get("temp") or [])])
        tz = ZoneInfo(tz_of.get(b["icao"], "UTC"))
        diffs = []
        for x in mets.get(b["icao"], []):
            if x.get("metarType") == "SPECI" or (x.get("rawOb") or "").startswith("SPECI"):
                continue
            a = _tgroup_c(x.get("rawOb"))
            if a is None or not len(ts) or not 10 <= datetime.fromtimestamp(x["obsTime"], tz).hour < 17:
                continue
            i = int(np.argmin(np.abs(ts - x["obsTime"])))
            if abs(ts[i] - x["obsTime"]) <= 300 and np.isfinite(tc[i]):
                diffs.append(tc[i] - a)
        if len(diffs) < 10:
            rows.append(dict(b, status=f"too few daytime matches ({len(diffs)}); readings {len(ts)}"))
            continue
        v = np.array(diffs)
        rms = float(np.sqrt(np.mean((v - b["week1_off_day"]) ** 2)))
        drift = float(np.median(v)) - b["week1_off_day"]
        keep = rms <= 0.9 and abs(drift) <= 0.5
        rows.append(dict(b, n_day=len(v), off_now=round(float(np.median(v)), 2), drift=round(drift, 2),
                         rms_fixed=round(rms, 2), status=("KEEP, tier A" if keep and rms <= 0.5 else
                                                          "KEEP, tier B" if keep else "DROP")))
    stamp = now.strftime("%Y-%m-%d")
    json.dump(rows, open(os.path.join(data, f"recheck_{stamp}.json"), "w"), indent=1, ensure_ascii=False)
    print(f"Watch-list re-check {stamp} (7 days, 10–17 local, week-1 offset fixed):")
    for r in rows:
        extra = (f"n{r['n_day']:3}  offset now {r['off_now']:+.2f} (drift {r['drift']:+.2f})  rms {r['rms_fixed']:.2f}"
                 if "rms_fixed" in r else "")
        print(f"  {r['icao']} {r['role']:6} {r['name'][:26]:26} {extra:58} → {r['status']}")


if __name__ == "__main__":
    a = sys.argv
    if a[1] == "recheck":
        recheck(*a[2:5])
        sys.exit(0)
    {"catalogue": lambda: catalogue(a[2]), "near": lambda: near(*a[2:5]), "obs": lambda: obs(*a[2:4]),
     "metars": lambda: metars(*a[2:4]), "compare": lambda: compare(*a[2:5])}[a[1]]()
