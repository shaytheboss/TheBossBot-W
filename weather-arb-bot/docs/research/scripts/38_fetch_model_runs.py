"""Fetch, for each station and event day, the freshest model run available at 10:00 and 11:00 local (R-2026-11-30a).

For the owner's intraday idea (which model tracks this morning best → today's
max). Open-Meteo's single-runs API returns one run exactly as it was published,
so a test built on it has no look-ahead (the plain forecast and
historical-forecast APIs fill past hours from later runs).

Run used at decision time T: the latest 00/06/12/18Z cycle with init ≤ T − 8 h
(UTC) — ECMWF is public ~7 h after init, the others sooner (the Forecaster,
R-2026-11-30a). A model without that cycle (e.g. GEM has no 06/18Z) falls back
to its previous cycle. Models: ECMWF IFS 0.25, GFS, ICON, JMA GSM, GEM, ARPEGE,
UKMO (AIFS — same analysis as IFS, 6-hourly — and CMA, unknown delay, dropped;
BOM is not served). Hourly 2 m temperature, 36 h, at the station's lat/lon from
`docs/team/adama/stations.json`, cities from `16_`'s table, Hong Kong skipped.

Writes `<DATA>/om_asof/<ICAO>/<YYYYMMDDHH>.json` = {model: {run, time, v}}.
~1,500 requests a month, 5 at a time; re-running skips what exists, and a
station-run missing more than one model is not written (a rate limit), so the
next pass fetches it again.

    python -I 38_fetch_model_runs.py <DATA> [first_day=2026-11-01] [last_day=2026-11-27] [hours=10,11]
"""
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from importlib import import_module
from zoneinfo import ZoneInfo

import httpx

S = D0 = D1 = None                        # set from the command line in main(); importable by 39_
MODELS = ["ecmwf_ifs025", "gfs_seamless", "icon_seamless", "jma_gsm", "gem_global",
          "meteofrance_arpege_world", "ukmo_global_deterministic_10km"]
ALIAS = {"ecmwf_ifs025": "ecmwf_ifs", "gfs_seamless": "gfs", "icon_seamless": "icon", "jma_gsm": "jma_gsm",
         "gem_global": "gem", "meteofrance_arpege_world": "arpege", "ukmo_global_deterministic_10km": "ukmo_global"}
TIMES, LAG_H = (10, 11), 8
URL = "https://single-runs-api.open-meteo.com/v1/forecast"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CITY = import_module("16_speci_settlement_check").CITY
STATIONS = os.path.join(HERE, "..", "..", "team", "adama", "stations.json")


def run_for(day, zone, hour):
    t = datetime(day.year, day.month, day.day, hour, tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)
    t -= timedelta(hours=LAG_H)
    return t.replace(hour=t.hour - t.hour % 6, minute=0, second=0, microsecond=0)


def get(cl, params):
    for attempt in range(5):
        try:
            r = cl.get(URL, params=params)
        except httpx.HTTPError:
            time.sleep(5 + 10 * attempt)
            continue
        if r.status_code == 429:                 # the free tier's limit (the egress address may be shared)
            time.sleep(90)
            continue
        return r
    return None


def fetch(cl, lat, lon, run, models):
    base = {"latitude": lat, "longitude": lon, "hourly": "temperature_2m", "forecast_hours": 36, "timezone": "GMT"}
    out, todo = {}, list(models)
    while todo:
        r = get(cl, {**base, "run": run.strftime("%Y-%m-%dT%H:%M"), "models": ",".join(todo)})
        if r is None:
            break
        if r.status_code == 200:
            h = r.json()["hourly"]
            for m in todo:
                v = h.get(f"temperature_2m_{m}") if len(todo) > 1 else h.get("temperature_2m")
                if v:
                    out[m] = {"run": run.strftime("%Y%m%d%H"), "time": h["time"], "v": v}
            break
        m = re.search(r"Model: (\w+)", r.text)
        name = m.group(1) if m else ""
        name = next((x for x in todo if x == name or ALIAS.get(x, "\0") in name), None)
        if name is None:
            if len(todo) == 1:
                break
            for x in todo:                        # unknown message: one model at a time
                out.update(fetch(cl, lat, lon, run, [x]))
            break
        todo.remove(name)                         # that model has no such run: try the rest
    return out


def task(args):
    icao, lat, lon, run = args
    path = os.path.join(S, "om_asof", icao, run.strftime("%Y%m%d%H") + ".json")
    if os.path.exists(path):
        return 0
    with httpx.Client(timeout=90, headers={"User-Agent": "research-script"}) as cl:
        first = [m for m in MODELS if not (m == "gem_global" and run.hour % 12)]   # GEM has no 06/18Z run
        out = fetch(cl, lat, lon, run, first)
        for m in [m for m in MODELS if m not in out]:
            for back in (6, 12):                  # e.g. GEM has no 06/18Z run
                got = fetch(cl, lat, lon, run - timedelta(hours=back), [m])
                if got:
                    out.update(got)
                    break
    if len(out) < len(MODELS) - 1:            # a rate limit or an outage: leave it for the next pass
        return 0
    json.dump(out, open(path, "w"))
    return 1


def main():
    global S, D0, D1
    S = sys.argv[1]
    D0 = date.fromisoformat(sys.argv[2] if len(sys.argv) > 2 else "2026-11-01")
    D1 = date.fromisoformat(sys.argv[3] if len(sys.argv) > 3 else "2026-11-27")
    hours = tuple(int(h) for h in sys.argv[4].split(",")) if len(sys.argv) > 4 else TIMES
    st = {v["icao"]: (v["lat"], v["lon"]) for v in json.load(open(STATIONS)).values()}
    jobs = set()
    for city, (icao, zone, _unit) in CITY.items():
        if city == "hong-kong" or icao not in st:
            continue
        os.makedirs(os.path.join(S, "om_asof", icao), exist_ok=True)
        d = D0
        while d <= D1:
            for hour in hours:
                jobs.add((icao, *st[icao], run_for(d, zone, hour)))
            d += timedelta(days=1)
    jobs = sorted(jobs)
    print(f"{len(jobs)} (station, run) pairs", flush=True)
    done = 0
    with ThreadPoolExecutor(5) as ex:
        for i, n in enumerate(ex.map(task, jobs)):
            done += n
            if i % 200 == 0:
                print(f"  {i}/{len(jobs)} ({done} fetched)", flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
