"""Private weather stations near the settlement airport — can one tell the airport's reading before the METAR? (R-2026-12-17b)

The owner's example (17.12): a home station (WH2900, Monte Grande) a few km
from Ezeiza showed 32 °C six minutes ago while the METAR was 50 min old. If a
nearby station tracks the airport closely, a bucket the airport has already
passed could be bought NO before the report. In Buenos Aires the price waits
for the report (84% of a dying bucket's price is still there 1 min before the
observation, `35_`).

Free, lawful source with history: NOAA MADIS public mesonet (CWOP/APRS home
stations, MesoWest, state networks …), hourly netCDF at
madis-data.ncep.noaa.gov/madisPublic1/data/archive/YYYY/MM/DD/LDAD/mesonet/netCDF/
(~33 MB per hour, all stations worldwide). Truth for the US: IEM's one-minute
ASOS (whole °F). The Monte Grande station itself is not in MADIS.

    python -I 52_pws_vs_airport.py fetch  <DATA> <AIRPORTS.json> 2026-11-22 2026-11-27 17-24
    python -I 52_pws_vs_airport.py screen <DATA> <ASOS1MIN_DIR> 2026-11-22 2026-11-27
    (stage 2, the trading rule in RESEARCH.md, is written only if stage 1 passes)

`fetch` keeps stations within 15 km of each airport (`AIRPORTS.json`: ICAO →
[lat, lon, elev]) → `<DATA>/pws_near.csv`; raw files are deleted. Needs netCDF4.
"""
import csv
import gzip
import json
import math
import os
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import numpy as np

BASE = "https://madis-data.ncep.noaa.gov/madisPublic1/data/archive"
UA = {"User-Agent": "research-script (weather study)"}
COLS = ["icao", "station", "provider", "dist_km", "elev", "tobs", "trcv", "t_c", "qc"]
US = {"KATL": "America/New_York", "KAUS": "America/Chicago", "KDAL": "America/Chicago", "KDEN": "America/Denver",
      "KHOU": "America/Chicago", "KLAX": "America/Los_Angeles", "KLGA": "America/New_York", "KMIA": "America/New_York",
      "KORD": "America/Chicago", "KSEA": "America/Los_Angeles", "KSFO": "America/Los_Angeles"}


def _s(a):
    return np.array([b"".join(r).decode("latin1").strip("\x00 ") for r in a])


def extract(nc_path, airports, radius_km=15.0):
    import netCDF4
    d = netCDF4.Dataset(nc_path)
    g = lambda k: np.ma.filled(d.variables[k][:].astype(float), np.nan)  # noqa: E731
    lat, lon, t = g("latitude"), g("longitude"), g("temperature")
    tobs, trcv, elev = g("observationTime"), g("receivedTime"), g("elevation")
    sid, prov = _s(d.variables["stationId"][:]), _s(d.variables["dataProvider"][:])
    qc = np.array([x.decode("latin1") if isinstance(x, bytes) else str(x)
                   for x in np.ma.filled(d.variables["temperatureDD"][:], b" ")])
    out = []
    for icao, (la, lo, _el) in airports.items():
        dk = 111.2 * np.hypot(lat - la, (lon - lo) * math.cos(math.radians(la)))
        for i in np.where((dk <= radius_km) & np.isfinite(t))[0]:
            out.append([icao, sid[i], prov[i], round(float(dk[i]), 2), "" if not np.isfinite(elev[i]) else
                        round(float(elev[i])), int(tobs[i]), "" if not np.isfinite(trcv[i]) else int(trcv[i]),
                        round(float(t[i]) - 273.15, 2), qc[i]])
    d.close()
    return out


def fetch(data, airports_path, first, last, hours):
    os.makedirs(data, exist_ok=True)
    airports = {k: v for k, v in json.load(open(airports_path)).items()}
    h0, h1 = (int(x) for x in hours.split("-"))
    log_path, out_path = os.path.join(data, "pws_files.csv"), os.path.join(data, "pws_near.csv")
    done = {r.split(",")[0] for r in open(log_path)} if os.path.exists(log_path) else set()
    new = not os.path.exists(out_path)
    w = csv.writer(open(out_path, "a", newline=""))
    if new:
        w.writerow(COLS)
    log = open(log_path, "a")
    d = date.fromisoformat(first)
    while d <= date.fromisoformat(last):
        for h in range(h0, h1):
            t = datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + timedelta(hours=h)
            name = t.strftime("%Y%m%d_%H00")
            if name in done:
                continue
            url = f"{BASE}/{t:%Y/%m/%d}/LDAD/mesonet/netCDF/{name}.gz"
            nc = os.path.join(data, name + ".nc")
            for attempt in range(4):
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r:
                        open(nc, "wb").write(gzip.decompress(r.read()))
                    break
                except Exception as e:  # noqa: BLE001
                    if getattr(e, "code", None) == 404 or attempt == 3:
                        nc = None
                        break
                    time.sleep(20 * (attempt + 1))
            if not nc:
                print(f"  {name}: not available", flush=True)
                continue
            rows = extract(nc, airports)
            os.remove(nc)
            w.writerows(rows)
            log.write(f"{name},{len(rows)}\n")
            log.flush()
            print(f"  {name}: {len(rows)} reports near the airports", flush=True)
            time.sleep(2)
        d += timedelta(days=1)


def load_asos(dirpath, icao):
    out = {}
    p = os.path.join(dirpath, f"{icao}.csv")
    if os.path.exists(p):
        for row in csv.DictReader(open(p)):
            try:
                t = datetime.strptime(row["valid(UTC)"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp()
                out[int(t)] = (float(row["tmpf"]) - 32) * 5 / 9
            except (ValueError, KeyError, TypeError):
                continue
    return out


def screen(data, asos_dir, first, last):
    """Stage 1: each station within 10 km vs the airport's one-minute reading (same minute), US afternoons."""
    from zoneinfo import ZoneInfo
    lo, hi = date.fromisoformat(first), date.fromisoformat(last)
    rows = [r for r in csv.DictReader(open(os.path.join(data, "pws_near.csv")))
            if r["icao"] in US and float(r["dist_km"]) <= 10 and r["qc"].strip() not in ("X", "B", "Q")]
    by = defaultdict(list)
    for r in rows:
        by[(r["icao"], r["station"], r["provider"], r["dist_km"])].append(r)
    asos = {k: load_asos(asos_dir, k) for k in US}
    res = []
    for (icao, st, pv, dk), rs in by.items():
        tz = ZoneInfo(US[icao])
        diffs, lags, seen = [], [], set()
        for r in rs:
            t = int(r["tobs"])
            lt = datetime.fromtimestamp(t, tz)
            if not (lo <= lt.date() <= hi) or not (11 <= lt.hour < 17) or t in seen:
                continue
            seen.add(t)
            a = asos[icao].get(t - t % 60)
            if a is None:
                continue
            diffs.append(float(r["t_c"]) - a)
            if r["trcv"]:
                lags.append((int(r["trcv"]) - t) / 60)
        if len(diffs) < 30:
            continue
        v = np.array(diffs)
        off = float(np.median(v))
        days = len({datetime.fromtimestamp(int(r["tobs"]), tz).date() for r in rs})
        res.append(dict(icao=icao, st=st, pv=pv, dk=float(dk), n=len(v), per_h=len(v) / max(1, days) / 6,
                        off=off, sd=float(np.std(v - off)), p90=float(np.percentile(np.abs(v - off), 90)),
                        lag=float(np.median(lags)) if lags else float("nan")))
    print(f"Stage 1 — stations ≤ 10 km, 11:00–17:00 local, {first}..{last}: station minus airport (°C)")
    passed = set()
    for icao in US:
        s = sorted([x for x in res if x["icao"] == icao], key=lambda x: x["sd"])
        print(f"  {icao}: {len(s)} stations")
        for x in s[:4]:
            print(f"     {x['st']:10} {x['pv']:10} {x['dk']:4.1f} km  n{x['n']:4} ({x['per_h']:.1f}/h)  offset "
                  f"{x['off']:+5.2f}  sd {x['sd']:4.2f}  |res| p90 {x['p90']:4.2f}  MADIS receipt lag {x['lag']:4.1f} min")
        if s and s[0]["sd"] <= 0.6 and s[0]["per_h"] >= 4:
            passed.add(icao)
    print(f"\nSTAGE 1 BAR (best station sd ≤ 0.6 °C and ≥ 4 readings/h, at ≥ 3 airports): {len(passed)} airports "
          f"{sorted(passed)} → {'PASSES' if len(passed) >= 3 else 'FAILS'}")
    json.dump([x for x in res], open(os.path.join(data, "stage1.json"), "w"), indent=1)


def trade(data, *market_dirs, margin_override=None):
    """Stage 2 (pre-registered in R-2026-12-17b): buy NO when the corrected station reading has passed a
    bucket's top by m °F while the routine reports still allow it. Each market dir holds `metar_rcpt/` and
    `ph/` (from `32_`/`48_ fetch` and `04_`)."""
    import math as _m
    from importlib import import_module
    from zoneinfo import ZoneInfo
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "team", "mispar"))
    import stats_toolkit as tk
    saved, sys.argv = sys.argv, ["16_", data]
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    m16 = import_module("16_speci_settlement_check")
    sys.argv = saved
    city_of = {v[0]: c for c, v in m16.CITY.items()}
    st1 = json.load(open(os.path.join(data, "stage1.json")))
    chosen = {}
    for x in sorted(st1, key=lambda x: x["sd"]):
        if x["sd"] <= 0.6 and x["per_h"] >= 4 and x["icao"] not in chosen:
            chosen[x["icao"]] = x
    excl = {f"2026-11-{d}" for d in range(22, 28)}
    reads = defaultdict(list)
    for r in csv.DictReader(open(os.path.join(data, "pws_near.csv"))):
        c = chosen.get(r["icao"])
        if c and r["station"] == c["st"] and r["provider"] == c["pv"] and r["qc"].strip() not in ("X", "B", "Q"):
            tf = (float(r["t_c"]) - c["off"]) * 1.8 + 32
            reads[r["icao"]].append((int(r["tobs"]), int(r["trcv"]) if r["trcv"] else None, tf))
    for k in reads:
        reads[k] = sorted(set(reads[k]))
    print("Stage 2 stations: " + ", ".join(
        f"{k} {v['st']} (offset {v['off']:+.2f} °C, sd {v['sd']:.2f}, m "
        f"{max(1, _m.ceil(2 * v['sd'] * 1.8)) if margin_override is None else margin_override}°F)"
        for k, v in sorted(chosen.items())))
    trades = []
    for mdir in market_dirs:
        meta = json.load(open(os.path.join(mdir, "ph", "ph_meta.json")))
        z = np.load(os.path.join(mdir, "ph", "ph_series.npz"))

        def mid(tok, t, z=z):
            k = f"t_{tok}"
            if k not in z.files:
                return None
            tt, pp = z[k], z[f"p_{tok}"]
            i = np.searchsorted(tt, t, side="right") - 1
            return None if i < 0 or t - tt[i] > 1800 else float(pp[i])
        markets = defaultdict(dict)
        for x in meta:
            markets[(x["city"], x["day"])][x["bucket"]] = (m16.parse_bucket(x["bucket"]), x["token"])
        for icao, c in chosen.items():
            city = city_of[icao]
            _, zone, unit = m16.CITY[city]
            tz = ZoneInfo(zone)
            m = max(1, _m.ceil(2 * c["sd"] * 1.8)) if margin_override is None else margin_override
            path = os.path.join(mdir, "metar_rcpt", f"{icao}.json")
            if not os.path.exists(path):
                continue
            reps = json.load(open(path))
            for (cty, day), bk in markets.items():
                if cty != city or day in excl:
                    continue
                rows = []
                for x in reps:
                    raw = x.get("rawOb") or ""
                    if raw.startswith("SPECI") or x.get("metarType") == "SPECI":
                        continue
                    if datetime.fromtimestamp(x["obsTime"], timezone.utc).astimezone(tz).date().isoformat() != day:
                        continue
                    tc, _ = m16.temp_c(raw)
                    if tc is not None:
                        rows.append((x["obsTime"], m16.whole(tc, unit)))
                if not rows:
                    continue
                day_max = max(v for _, v in rows)
                d0 = datetime.fromisoformat(day).replace(tzinfo=tz).timestamp()
                pts = [p for p in reads[icao] if d0 + 6 * 3600 <= p[0] < d0 + 86400]
                for b, ((lo, hi), tok) in bk.items():
                    if hi >= 10 ** 6:
                        continue
                    for tobs, trcv, tf in pts:
                        if tf <= hi + m:
                            continue
                        rm = max((v for ot, v in rows if ot <= tobs), default=-999)
                        if rm > hi:
                            break
                        e1 = mid(tok, (trcv or tobs) + 60)
                        e2 = mid(tok, tobs + 120)
                        if e1 is None or e1 < 0.02:
                            break
                        trades.append(dict(icao=icao, day=day, bucket=b, dead=int(day_max > hi), e1=e1, e2=e2,
                                           lag=((trcv or tobs) - tobs) / 60))
                        break
    days = sorted({t["day"] for t in trades})
    if not trades:
        print("no trades")
        return
    cut = days[len(days) // 2]
    print(f"{len(trades)} trades on {len({(t['icao'], t['day']) for t in trades})} city-days ({days[0]}..{days[-1]}); "
          f"died {np.mean([t['dead'] for t in trades]):.1%}; MADIS receipt lag median "
          f"{np.median([t['lag'] for t in trades]):.1f} min")
    for key, label in (("e1", "NO at the mid, MADIS receipt + 1 min  ← the bar"), ("e2", "NO at the mid, obs + 2 min (APRS)")):
        for sel, name in ((lambda t: True, "all"), (lambda t: t["day"] < cut, f"< {cut}"), (lambda t: t["day"] >= cut,
                                                                                            f"≥ {cut}")):
            s = [t for t in trades if sel(t) and t[key] is not None]
            if len(s) < 2:
                continue
            v = [t["dead"] - (1 - t[key]) for t in s]
            a = tk.clustered_mean(v, [(t["icao"], t["day"]) for t in s])
            v3 = [x - 0.03 for x in v]
            print(f"  {label:48} {name:12} n{len(s):4}  NO priced {np.mean([1 - t[key] for t in s]):.3f}  "
                  f"edge {100 * a['mean']:+5.1f}¢ (t {a['t']:+.2f})  minus 3¢: {100 * np.mean(v3):+5.1f}¢")
    print("  per airport (receipt + 1 min):")
    for icao in sorted(chosen):
        s = [t for t in trades if t["icao"] == icao and t["e1"] is not None]
        if s:
            print(f"    {icao}: n{len(s):3}  died {np.mean([t['dead'] for t in s]):.0%}  "
                  f"edge {100 * np.mean([t['dead'] - (1 - t['e1']) for t in s]):+5.1f}¢")


if __name__ == "__main__":
    if sys.argv[1] == "trade":
        mo = None
        args = sys.argv[2:]
        if args and args[-1].startswith("--margin="):
            mo = int(args.pop()[9:])
        trade(*args, margin_override=mo)
    else:
        {"fetch": lambda: fetch(*sys.argv[2:7]), "screen": lambda: screen(*sys.argv[2:6])}[sys.argv[1]]()
