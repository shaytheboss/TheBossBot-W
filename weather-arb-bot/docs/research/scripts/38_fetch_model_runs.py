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
Stations sharing a run go in one request (≤ 16 each, 3 at a time); re-running skips
what exists, and a station-run missing more than one model is not written (a
rate limit), so the next pass fetches it again.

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
    """GET with retries. The free tier (10,000 calls a day, reset 00:00 UTC; a 16-station request
    costs 16) counts per egress address, and the cloud proxy's addresses are shared with others:
    a 429 waits a minute; once most addresses are spent, the next pass after midnight UTC finishes."""
    for attempt in range(5):
        try:
            r = cl.get(URL, params=params)
        except httpx.HTTPError:
            time.sleep(5 + 10 * attempt)
            continue
        if r.status_code == 429:
            time.sleep(61)
            continue
        return r
    return None


def fetch(cl, locs, run, models):
    """One run of `models` at several stations in one request: {icao: {model: {run, time, v}}}.

    Models are read by name only; a model the archive lacks is either refused
    with a 400 naming it (removed and retried) or silently left out (it simply
    stays missing and the caller falls back to an older run)."""
    base = {"latitude": ",".join(str(x[1]) for x in locs), "longitude": ",".join(str(x[2]) for x in locs),
            "hourly": "temperature_2m", "forecast_hours": 36, "timezone": "GMT"}
    out, todo = {x[0]: {} for x in locs}, list(models)
    while todo:
        r = get(cl, {**base, "run": run.strftime("%Y-%m-%dT%H:%M"), "models": ",".join(todo)})
        if r is None:
            break
        if r.status_code == 200:
            js = r.json()
            js = js if isinstance(js, list) else [js]
            for (icao, lat, lon), j in zip(locs, js):
                if abs(j.get("latitude", 999) - lat) > 0.6 or abs(j.get("longitude", 999) - lon) > 0.6:
                    continue                      # not this station's grid point: never mislabel
                h = j.get("hourly", {})
                for m in todo:
                    v = h.get(f"temperature_2m_{m}") if len(todo) > 1 else h.get("temperature_2m")
                    if v and any(x is not None for x in v):
                        out[icao][m] = {"run": run.strftime("%Y%m%d%H"), "time": h["time"], "v": v}
            break
        m = re.search(r"Model: (\w+)", r.text)
        name = m.group(1) if m else ""
        name = next((x for x in todo if x == name or ALIAS.get(x, "\0") in name), None)
        if name is None:
            if len(todo) == 1:
                break
            for x in todo:                        # unknown message: one model at a time
                for icao, got in fetch(cl, locs, run, [x]).items():
                    out[icao].update(got)
            break
        todo.remove(name)                         # that model has no such run: try the rest
    return out


def task(args):
    """All stations whose decision falls on the same run, in requests of up to 16 stations."""
    run, locs = args
    pending = [x for x in locs if not os.path.exists(os.path.join(S, "om_asof", x[0], run.strftime("%Y%m%d%H") + ".json"))]
    if not pending:
        return 0
    with httpx.Client(timeout=120, headers={"User-Agent": "research-script"}) as cl:
        first = [m for m in MODELS if not (m == "gem_global" and run.hour % 12)]   # GEM has no 06/18Z run
        out = fetch(cl, pending, run, first)
        for m in MODELS:
            need = [x for x in pending if m not in out[x[0]]]
            for back in (6, 12):                  # the model lacks this cycle: its previous one
                if not need:
                    break
                for icao, got in fetch(cl, need, run - timedelta(hours=back), [m]).items():
                    out[icao].update(got)
                need = [x for x in need if m not in out[x[0]]]
    done = 0
    for icao, _lat, _lon in pending:
        if len(out[icao]) >= len(MODELS) - 1:     # else a rate limit or an outage: the next pass retries
            json.dump(out[icao], open(os.path.join(S, "om_asof", icao, run.strftime("%Y%m%d%H") + ".json"), "w"))
            done += 1
    return done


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
    groups = {}
    for icao, lat, lon, run in sorted(jobs):
        groups.setdefault(run, []).append((icao, lat, lon))
    batches = [(run, locs[i:i + 16]) for run, locs in sorted(groups.items()) for i in range(0, len(locs), 16)]
    print(f"{len(jobs)} (station, run) pairs in {len(batches)} requests", flush=True)
    done = 0
    with ThreadPoolExecutor(3) as ex:
        for i, n in enumerate(ex.map(task, batches)):
            done += n
            if i % 50 == 0:
                print(f"  {i}/{len(batches)} ({done} station-runs fetched)", flush=True)
    print(f"done ({done} station-runs fetched)", flush=True)


if __name__ == "__main__":
    main()
