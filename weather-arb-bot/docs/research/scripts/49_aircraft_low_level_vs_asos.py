"""Aircraft temperatures near the settlement airport vs the airport's own sensor (R-2026-12-16a).

The owner's idea: aircraft taking off and landing measure the air temperature.
Could those reports tell us the airport's 2 m reading before the METAR? (The
market reprices at the METAR; the one-minute sensor leads it by ~35 min, but
no free live feed of that sensor exists — R-2026-11-29i, R-2026-12-10a.)

Source: NOAA MADIS, Aircraft Based Observations (ACARS/AMDAR/TAMDAR, the
aircraft's own temperature probe). Terms (madis.ncep.noaa.gov/acars_restrictions):
**WVSS-II aircraft are public in real time; everything else only once 48 h
old**, and real-time restricted data may not go to commercial users. So:

* `fetch`   — the public archive (all aircraft, ≥ 48 h old) for chosen days and
  UTC hours; keeps only reports within 15 km of the 11 US settlement airports
  and ≤ 1,000 m above the field → `<DATA>/acft_near.csv` (raw files deleted).
* `compare` — each report ≤ 500 m above the field against IEM's one-minute
  ASOS reading of the same minute (whole °F): bias and spread by height band,
  airport, WVSS (the real-time-public subset) or not, and the dry-adiabatic
  adjustment. The pass bar (written before running it) is in RESEARCH.md.
* `live`    — polls the public real-time folder every 10 minutes and records
  when each near-airport report first appears → its delay after the
  observation (what a live reader would get), and how many arrive per hour.

Needs `netCDF4` (`pip install netCDF4 numpy`; a separate venv is fine). Public
endpoints, one file at a time.

    python -I 49_aircraft_low_level_vs_asos.py fetch <DATA> 2026-11-27 2026-12-08 14-24
    python -I 49_aircraft_low_level_vs_asos.py compare <DATA> <ASOS1MIN_DIR>
    python -I 49_aircraft_low_level_vs_asos.py live <DATA> <minutes>
"""
import csv
import gzip
import math
import os
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import numpy as np

BASE = "https://madis-data.ncep.noaa.gov/madisPublic1/data"
UA = {"User-Agent": "research-script (weather study)"}
# lat, lon, field elevation (m) — aviationweather stationinfo
ST = {"KATL": (33.62972, -84.44223, 309), "KAUS": (30.1831, -97.68063, 148), "KDAL": (32.83836, -96.83584, 148),
      "KDEN": (39.84657, -104.65623, 1656), "KHOU": (29.64582, -95.28214, 13), "KLAX": (33.93817, -118.3866, 30),
      "KLGA": (40.77945, -73.88027, 9), "KMIA": (25.78806, -80.31692, 1), "KORD": (41.96017, -87.93161, 202),
      "KSEA": (47.44467, -122.31442, 115), "KSFO": (37.61961, -122.36561, 2)}
COLS = ["icao", "tobs", "h_agl", "dist_km", "bearing", "t_c", "wdir", "wspd", "wvss", "tail", "orig", "dest", "t_dd",
        "src", "seen"]
RADIUS_KM, MAX_AGL = 30.0, 1500.0


def _s(a):
    return np.array([b"".join(r).decode("latin1").strip("\x00 ") for r in a])


def near_records(path, seen=""):
    """Reports within 30 km of an airport and ≤ 1,500 m above it, from one MADIS ACARS netCDF file,
    with the bearing from the airport (to tell upwind from downwind) and the aircraft's wind."""
    import netCDF4
    d = netCDF4.Dataset(path)
    g = lambda k: np.ma.filled(d.variables[k][:].astype(float), np.nan)  # noqa: E731
    lat, lon, t, tobs = g("latitude"), g("longitude"), g("temperature"), g("timeObs")
    gps, alt, mr = g("GPSaltitude"), g("altitude"), g("waterVaporMR")
    wdir, wspd = g("windDir"), g("windSpeed")
    hgt = np.where(np.isfinite(gps), gps, alt)
    tail, orig, dest = _s(d.variables["en_tailNumber"][:]), _s(d.variables["origAirport"][:]), _s(
        d.variables["destAirport"][:])
    tdd = np.array([x.decode("latin1") if isinstance(x, bytes) else str(x) for x in
                    np.ma.filled(d.variables["temperatureDD"][:], b" ")])
    src = np.array(d.variables["dataSource"][:])
    out = []
    for icao, (la, lo, el) in ST.items():
        dx, dy = (lon - lo) * math.cos(math.radians(la)), lat - la
        dkm = 111.2 * np.hypot(dy, dx)
        brg = (np.degrees(np.arctan2(dx, dy)) + 360) % 360
        m = np.isfinite(lat) & np.isfinite(t) & (dkm <= RADIUS_KM) & (hgt - el <= MAX_AGL)
        for i in np.where(m)[0]:
            out.append([icao, int(tobs[i]), round(float(hgt[i] - el), 1), round(float(dkm[i]), 2),
                        round(float(brg[i])), round(float(t[i]) - 273.15, 2),
                        "" if not np.isfinite(wdir[i]) else round(float(wdir[i])),
                        "" if not np.isfinite(wspd[i]) else round(float(wspd[i]), 1),
                        int(np.isfinite(mr[i])), tail[i], orig[i], dest[i], tdd[i], int(src[i]), seen])
    d.close()
    return out


def _get(url, path):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
                open(path, "wb").write(r.read())
            return True
        except Exception as e:  # noqa: BLE001 — network: retry, then give up on this file
            if getattr(e, "code", None) == 404:
                return False
            time.sleep(15 * (attempt + 1))
    return False


def fetch(data, first, last, hours):
    os.makedirs(data, exist_ok=True)
    h0, h1 = (int(x) for x in hours.split("-"))
    out_path = os.path.join(data, "acft_near.csv")
    done = set()
    if os.path.exists(out_path):
        done = {r["file"] for r in csv.DictReader(open(os.path.join(data, "acft_files.csv")))} if os.path.exists(
            os.path.join(data, "acft_files.csv")) else set()
    w = csv.writer(open(out_path, "a", newline=""))
    if not done:
        w.writerow(COLS)
    log = open(os.path.join(data, "acft_files.csv"), "a")
    if not done:
        log.write("file,n\n")
    d = date.fromisoformat(first)
    while d <= date.fromisoformat(last):
        for h in range(h0, h1):
            t = datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + timedelta(hours=h)
            name = t.strftime("%Y%m%d_%H00")
            if name in done:
                continue
            url = f"{BASE}/archive/{t:%Y/%m/%d}/point/acars/netcdf/{name}.gz"
            gz = os.path.join(data, name + ".gz")
            if not _get(url, gz):
                print(f"  {name}: not available")
                continue
            nc = gz[:-3]
            open(nc, "wb").write(gzip.decompress(open(gz, "rb").read()))
            recs = near_records(nc)
            w.writerows(recs)
            log.write(f"{name},{len(recs)}\n")
            log.flush()
            os.remove(gz)
            os.remove(nc)
            print(f"  {name}: {len(recs)} near-airport reports", flush=True)
            time.sleep(2)
        d += timedelta(days=1)


def live(data, minutes):
    """Poll the public real-time folder; note when each near-airport report first appears."""
    os.makedirs(data, exist_ok=True)
    path = os.path.join(data, "acft_live.csv")
    seen = set()
    if os.path.exists(path):
        seen = {(r["tail"], r["tobs"]) for r in csv.DictReader(open(path))}
    w = csv.writer(open(path, "a", newline=""))
    if not seen:
        w.writerow(COLS)
    end = time.time() + 60 * float(minutes)
    while time.time() < end:
        now = datetime.now(timezone.utc)
        for back in (0, 1):
            t = now - timedelta(hours=back)
            name = t.strftime("%Y%m%d_%H00")
            gz = os.path.join(data, "live_" + name + ".gz")
            if not _get(f"{BASE}/point/acars/netcdf/{name}.gz", gz):
                continue
            nc = gz[:-3]
            open(nc, "wb").write(gzip.decompress(open(gz, "rb").read()))
            stamp = int(time.time())
            new = [r for r in near_records(nc, str(stamp)) if (r[6], str(r[1])) not in seen]
            for r in new:
                seen.add((r[6], str(r[1])))
            w.writerows(new)
            os.remove(gz)
            os.remove(nc)
            print(f"  {now:%H:%M} {name}: {len(new)} new near-airport reports", flush=True)
        time.sleep(600)


def load_asos(dirpath, icao):
    p = os.path.join(dirpath, f"{icao}.csv")
    out = {}
    if not os.path.exists(p):
        return out
    for row in csv.DictReader(open(p)):
        try:
            t = datetime.strptime(row["valid(UTC)"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp()
            out[int(t)] = (float(row["tmpf"]) - 32) * 5 / 9
        except (ValueError, KeyError, TypeError):
            continue
    return out


def compare(data, asos_dir):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "team", "mispar"))
    import stats_toolkit as tk
    rows = list(csv.DictReader(open(os.path.join(data, "acft_near.csv"))))
    asos = {k: load_asos(asos_dir, k) for k in ST}
    pairs = []
    for r in rows:
        if r["t_dd"].strip() in ("X", "B", "Q"):
            continue
        t, h = int(r["tobs"]), float(r["h_agl"])
        if h > 500 or float(r["dist_km"]) > 10:
            continue
        m = t - t % 60
        a = asos[r["icao"]].get(m, asos[r["icao"]].get(m - 60))
        if a is None:
            continue
        pairs.append(dict(icao=r["icao"], t=t, h=h, d=float(r["t_c"]) - a, d_adj=float(r["t_c"]) + 0.0098 * max(h, 0)
                          - a, wvss=r["wvss"] == "1", tail=r["tail"], day=datetime.fromtimestamp(t, timezone.utc).date()
                          .isoformat()))
    days = sorted({p["day"] for p in pairs})
    cut = days[len(days) // 2]
    print(f"{len(pairs)} aircraft reports ≤ 500 m above the field, ≤ 10 km, with a one-minute ASOS reading "
          f"({days[0]}..{days[-1]}; halves split at {cut})")

    def line(label, s, key="d"):
        if len(s) < 5:
            print(f"  {label:34} n={len(s)}")
            return None
        v = np.array([p[key] for p in s])
        flights = len({(p["tail"], p["day"]) for p in s})
        a = tk.clustered_mean(list(v), [(p["tail"], p["day"]) for p in s])
        print(f"  {label:34} n{len(s):5} ({flights:4} flights)  mean {a['mean']:+5.2f}  median {np.median(v):+5.2f}  "
              f"sd {np.std(v):4.2f}  |err| ≤0.5: {np.mean(np.abs(v - np.median(v)) <= 0.5):4.0%}  °C")
        return v

    for key, label in (("d", "aircraft − ASOS, raw"), ("d_adj", "after dry-adiabatic (+9.8 °C/km)")):
        print(f"\n{label}, by height above the field:")
        for lo, hi in ((-999, 50), (50, 150), (150, 300), (300, 500)):
            line(f"{max(lo, 0):3}–{hi} m", [p for p in pairs if lo <= p["h"] < hi], key)
    print("\n≤ 150 m, raw, by airport:")
    for k in ST:
        line(k, [p for p in pairs if p["icao"] == k and p["h"] < 150])
    print("\n≤ 150 m, raw — WVSS (public in real time) vs the rest:")
    line("WVSS", [p for p in pairs if p["h"] < 150 and p["wvss"]])
    line("not WVSS", [p for p in pairs if p["h"] < 150 and not p["wvss"]])

    print("\nPRE-REGISTERED BAR (≤ 150 m; airport bias from the first half removed in the second half):")
    res = []
    for k in ST:
        a = [p for p in pairs if p["icao"] == k and p["h"] < 150 and p["day"] < cut]
        b = [p for p in pairs if p["icao"] == k and p["h"] < 150 and p["day"] >= cut]
        if len(a) >= 10 and len(b) >= 10:
            bias = float(np.median([p["d"] for p in a]))
            res += [p["d"] - bias for p in b]
    if res:
        res = np.array(res)
        ok = np.std(res) <= 0.5 and abs(np.median(res)) <= 0.3
        print(f"  second half, n {len(res)}: median {np.median(res):+.2f} °C, sd {np.std(res):.2f} °C, within ±0.5 °C "
              f"{np.mean(np.abs(res) <= 0.5):.0%} → {'PASSES' if ok else 'FAILS'} (sd ≤ 0.5 and |median| ≤ 0.3)")


TZ = {"KATL": "America/New_York", "KAUS": "America/Chicago", "KDAL": "America/Chicago", "KDEN": "America/Denver",
      "KHOU": "America/Chicago", "KLAX": "America/Los_Angeles", "KLGA": "America/New_York", "KMIA": "America/New_York",
      "KORD": "America/Chicago", "KSEA": "America/Los_Angeles", "KSFO": "America/Los_Angeles"}


def ols_cluster(y, X, groups):
    """OLS with cluster-robust (CR1) standard errors. Returns (beta, t, r2)."""
    y, X = np.asarray(y, float), np.column_stack([np.ones(len(y))] + [np.asarray(x, float) for x in X])
    xtx_inv = np.linalg.inv(X.T @ X)
    beta = xtx_inv @ X.T @ y
    e = y - X @ beta
    meat = np.zeros((X.shape[1], X.shape[1]))
    idx = defaultdict(list)
    for i, g in enumerate(groups):
        idx[g].append(i)
    for rows in idx.values():
        s = X[rows].T @ e[rows]
        meat += np.outer(s, s)
    n, k, G = len(y), X.shape[1], len(idx)
    V = G / (G - 1) * (n - 1) / (n - k) * xtx_inv @ meat @ xtx_inv
    r2 = 1 - (e @ e) / ((y - y.mean()) @ (y - y.mean()))
    return beta, beta / np.sqrt(np.diag(V)), r2


def lead(data, asos_dir):
    """Bar C: does air measured near the field (aloft, 3–30 km) tell the airport's next-hour change?"""
    from zoneinfo import ZoneInfo
    rows = [r for r in csv.DictReader(open(os.path.join(data, "acft_near.csv")))
            if r["t_dd"].strip() not in ("X", "B", "Q") and 150 <= float(r["h_agl"]) <= 1500
            and 3 <= float(r["dist_km"]) <= 30]
    rep = defaultdict(list)
    for r in rows:
        theta = float(r["t_c"]) + 0.0098 * float(r["h_agl"])
        side = ""
        if r["wdir"] != "":
            diff = abs((float(r["bearing"]) - float(r["wdir"]) + 180) % 360 - 180)
            side = "up" if diff <= 60 else ("down" if diff >= 120 else "")
        rep[r["icao"]].append((int(r["tobs"]), theta, side))
    units = []
    for icao, reps in rep.items():
        reps.sort()
        ts = np.array([x[0] for x in reps])
        asos = load_asos(asos_dir, icao)
        tz = ZoneInfo(TZ[icao])
        days = sorted({datetime.fromtimestamp(x[0], tz).date() for x in reps})
        for d in days:
            t0 = datetime(d.year, d.month, d.day, 11, tzinfo=tz).timestamp()
            for k in range(31):                                   # 11:00 … 16:00 every 10 min
                t = int(t0 + 600 * k)
                now, later, before = asos.get(t), asos.get(t + 3600), asos.get(t - 1800)
                if now is None or later is None or before is None:
                    continue
                lo, hi = np.searchsorted(ts, t - 1200, side="right"), np.searchsorted(ts, t, side="right")
                win = reps[lo:hi]
                if not win:
                    continue
                u = dict(icao=icao, day=d.isoformat(), y=later - now, trend=now - before,
                         a_all=float(np.median([x[1] for x in win])) - now)
                for side in ("up", "down"):
                    s = [x[1] for x in win if x[2] == side]
                    u["a_" + side] = float(np.median(s)) - now if s else None
                units.append(u)
    days = sorted({u["day"] for u in units})
    cut = days[len(days) // 2]
    print(f"{len(units)} airport-times (11:00–16:00 local, every 10 min) with a report 150–1,500 m up, 3–30 km out, "
          f"in the last 20 min; days {days[0]}..{days[-1]}, halves split at {cut}")
    for key, label in (("a_all", "all reports"), ("a_up", "upwind reports"), ("a_down", "downwind reports")):
        base = defaultdict(list)
        for u in units:
            if u["day"] < cut and u[key] is not None:
                base[u["icao"]].append(u[key])
        off = {k: float(np.median(v)) for k, v in base.items() if len(v) >= 10}
        for half, sel in (("first half (offsets fitted here)", lambda u: u["day"] < cut),
                          ("SECOND HALF (the test)", lambda u: u["day"] >= cut)):
            s = [u for u in units if sel(u) and u[key] is not None and u["icao"] in off]
            if len(s) < 30:
                print(f"  {label:16} {half}: n={len(s)}")
                continue
            a = [u[key] - off[u["icao"]] for u in s]
            g = [(u["icao"], u["day"]) for u in s]
            b, t, r2 = ols_cluster([u["y"] for u in s], [a, [u["trend"] for u in s]], g)
            _, _, r2_0 = ols_cluster([u["y"] for u in s], [[u["trend"] for u in s]], g)
            print(f"  {label:16} {half:34} n{len(s):5} ({len(set(g)):3} airport-days)  "
                  f"A: {b[1]:+.3f} °C per °C (t {t[1]:+.2f})  trend: {b[2]:+.3f} (t {t[2]:+.2f})  "
                  f"R² {r2_0:.3f} → {r2:.3f}  | sd(A) {np.std(a):.2f} °C → 1 sd of A moves the next hour by "
                  f"{b[1] * np.std(a):+.3f} °C (sd of the next-hour change {np.std([u['y'] for u in s]):.2f})")
    print("\nBy airport, second half, all reports (A coefficient, t):")
    for icao in sorted(rep):
        s = [u for u in units if u["icao"] == icao and u["day"] >= cut]
        f = [u for u in units if u["icao"] == icao and u["day"] < cut]
        if len(s) < 30 or len(f) < 10:
            continue
        off = float(np.median([u["a_all"] for u in f]))
        b, t, _ = ols_cluster([u["y"] for u in s], [[u["a_all"] - off for u in s], [u["trend"] for u in s]],
                              [u["day"] for u in s])
        print(f"  {icao}: n{len(s):4}  A {b[1]:+.3f} (t {t[1]:+.2f})")


if __name__ == "__main__":
    {"fetch": lambda: fetch(*sys.argv[2:6]), "compare": lambda: compare(*sys.argv[2:4]),
     "live": lambda: live(*sys.argv[2:4]), "lead": lambda: lead(*sys.argv[2:4])}[sys.argv[1]]()
