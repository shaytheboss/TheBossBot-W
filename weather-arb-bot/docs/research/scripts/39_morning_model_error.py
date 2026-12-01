"""The owner's intraday idea: does each model's error this morning tell us today's max? (R-2026-11-30a)

On the event day, compare every model's hourly forecast with the routine METARs
received so far; the model that tracks the morning best — or every model
corrected by its morning error — may predict the settled max better than the
models alone, and better than the market.

Design fixed before looking (with the Forecaster's review):
  * forecasts: the freshest run available at T (init ≤ T − 8 h, 00/06/12/18Z),
    exactly as issued (single-runs API, `38_`); 7 models;
  * observations: routine METARs whose aviationweather receiptTime ≤ T;
  * morning window: reports observed in [max(sunrise + 1.5 h, T − 3 h), T) —
    night-time inversion errors do not carry to the afternoon;
  * the morning error e_m = mean(obs − forecast interpolated to the report);
    its ANOMALY a_m = e_m − (the same model's mean e_m on previous days, same
    city and T) — the raw error is mostly the grid point's fixed site bias;
  * b_m = the model's rolling max bias (actual − model max) on previous days;
  * every rolling quantity uses previous days only (≤ 14, needs ≥ 5).

Predictors of the settled max (°C internally; °F cities converted):
  P0     mean over models of (max_m + b_m)                 — no morning information
  P1raw  max_m of the model with the smallest |e_m| today  — the owner's idea, literally
  P1     max_m + b_m of the model with the smallest |a_m|  — the same, on anomalies
  P2     mean over models of (max_m + b_m + a_m)           — every model corrected, k = 1
  P3     mean over models of (max_m + b_m + k_T·a_m)       — k_T fitted on previous days

Step A: absolute error and exact-hit rate vs the settled value at T = 10 and 11,
halves, "max after T" days, clustered by city-day and by date; pre-check: per
city-day, rank correlation across models of |a_m| with |max error|.
Step B: N(μ, σ) per predictor and T, σ from previous days' residuals (pooled),
truncated at the running max received by T; calibration table; then buy the side
whose probability beats the YES mid at T + 1 min by ≥ 5 / 10 / 15¢, paying
mid + 2¢, one entry per bucket per day; P&L per share clustered by city-day.

Needs `<DATA>/om_asof/` (`38_`), `<DATA>/metar_rcpt/` (`32_`), `<DATA>/ph/` (`04_`).

    python -I 39_morning_model_error.py <DATA> [hours=10,11]

Hours after 11 use the run available at 11:00 (older than necessary — no look-ahead).
"""
import json
import math
import os
import statistics as st
import sys
from bisect import bisect_right
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from importlib import import_module
from zoneinfo import ZoneInfo

import numpy as np

S = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "team", "mispar"))
CITY = import_module("16_speci_settlement_check").CITY
m16 = import_module("16_speci_settlement_check")
m38 = import_module("38_fetch_model_runs")
import stats_toolkit as tk  # noqa: E402

temp_c, whole, parse_bucket = m16.temp_c, m16.whole, m16.parse_bucket
MODELS = m38.MODELS
TIMES = tuple(int(x) for x in sys.argv[2].split(",")) if len(sys.argv) > 2 else (10, 11)
RUN_HOURS = (10, 11)              # `38_` fetched the runs available at these local times; later T use 11:00's
PRED = ("P0", "P1raw", "P1", "P2", "P3")
BIAS_DAYS, MIN_PRIOR = 14, 5
DAYS = [date(2026, 11, 1) + timedelta(days=i) for i in range(27)]
STATIONS = {v["icao"]: (v["lat"], v["lon"]) for v in
            json.load(open(os.path.join(HERE, "..", "..", "team", "adama", "stations.json"))).values()}


def sunrise_utc(lat, lon, d):
    """NOAA approximation, ±2 min — enough for a window start."""
    n = d.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g)
                    - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    la = math.radians(lat)
    cos_ha = (math.cos(math.radians(90.833)) / (math.cos(la) * math.cos(decl)) - math.tan(la) * math.tan(decl))
    ha = math.degrees(math.acos(max(-1, min(1, cos_ha))))
    minutes = 720 - 4 * (lon + ha) - eqt
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() + 60 * minutes


def to_unit(c, unit):
    return c * 9 / 5 + 32 if unit == "F" else c


def interp(ts, vs, t):
    i = bisect_right(ts, t) - 1
    if i < 0 or i + 1 >= len(ts) or vs[i] is None or vs[i + 1] is None:
        return None
    return vs[i] + (vs[i + 1] - vs[i]) * (t - ts[i]) / (ts[i + 1] - ts[i])


def build_rows():
    rows = []
    for city, (icao, zone, unit) in sorted(CITY.items()):
        if city == "hong-kong" or not os.path.isdir(os.path.join(S, "om_asof", icao)) or icao not in STATIONS:
            continue
        tz = ZoneInfo(zone)
        lat, lon = STATIONS[icao]
        reps = []
        for x in json.load(open(os.path.join(S, "metar_rcpt", f"{icao}.json"))):
            raw = x.get("rawOb") or ""
            if raw.startswith("SPECI") or x.get("metarType") == "SPECI" or not x.get("receiptTime"):
                continue
            c, _ = temp_c(raw)
            if c is not None:
                rc = datetime.fromisoformat(x["receiptTime"].replace(" ", "T").replace("Z", "")).replace(
                    tzinfo=timezone.utc).timestamp()
                reps.append((x["obsTime"], c, rc))
        reps.sort()
        for day in DAYS:
            t0 = datetime(day.year, day.month, day.day, tzinfo=tz).timestamp()
            dreps = [r for r in reps if t0 <= r[0] < t0 + 86400]
            if len(dreps) < 12:
                continue
            settled = max(whole(c, unit) for _, c, _ in dreps)
            actual_c = max(c for _, c, _ in dreps)
            t_max = min(ot for ot, c, _ in dreps if whole(c, unit) == settled)
            sr = sunrise_utc(lat, lon, day)
            for T in TIMES:
                tT = t0 + T * 3600
                path = os.path.join(S, "om_asof", icao, m38.run_for(day, zone, min(T, max(RUN_HOURS))).strftime("%Y%m%d%H") + ".json")
                if not os.path.exists(path):
                    continue
                run = json.load(open(path))
                seen = [r for r in dreps if r[2] <= tT]
                lo_w = max(sr + 5400, tT - 3 * 3600)
                morning = [r for r in seen if lo_w <= r[0] < tT]
                if len(morning) < 2:
                    continue
                per = {}
                for m, x in run.items():
                    ts = [datetime.fromisoformat(t).replace(tzinfo=timezone.utc).timestamp() for t in x["time"]]
                    day_vals = [v for t, v in zip(ts, x["v"]) if v is not None and t0 <= t < t0 + 86400]
                    errs = [c - f for (ot, c, _) in morning if (f := interp(ts, x["v"], ot)) is not None]
                    if len(day_vals) >= 12 and len(errs) >= 2:
                        per[m] = (max(day_vals), st.mean(errs))
                if len(per) < 5:
                    continue
                rm = max(whole(c, unit) for _, c, _ in seen) if seen else -999
                rows.append(dict(city=city, unit=unit, day=day, T=T, tT=tT, settled=settled, actual_c=actual_c,
                                 per=per, rm=rm, after_T=t_max > tT, key=(city, day.isoformat())))
    return rows


def add_predictors(rows):
    hist = defaultdict(list)                      # (city, T, model) -> [(day, max_err, morning_err)]
    kpool = defaultdict(list)                     # T -> [(day, anomaly, residual after bias)]
    for r in sorted(rows, key=lambda r: (r["day"], r["city"], r["T"])):
        city, T, day = r["city"], r["T"], r["day"]
        maxes = {m: v[0] for m, v in r["per"].items()}
        errs = {m: v[1] for m, v in r["per"].items()}
        b, a, ok = {}, {}, True
        for m in maxes:
            ph = [x for x in hist[(city, T, m)] if day - timedelta(days=BIAS_DAYS) <= x[0] < day]
            if len(ph) < MIN_PRIOR:
                ok = False
                b[m], a[m] = 0.0, 0.0
            else:
                b[m] = st.mean(x[1] for x in ph)
                a[m] = errs[m] - st.mean(x[2] for x in ph)
        kp = [x for x in kpool[T] if x[0] < day]
        if len(kp) >= 100:
            xa, ya = np.array([x[1] for x in kp]), np.array([x[2] for x in kp])
            k = float(np.clip((xa * ya).sum() / max((xa * xa).sum(), 1e-9), 0, 1.5))
        else:
            k = 0.5
        best_raw = min(errs, key=lambda m: abs(errs[m]))
        best_a = min(a, key=lambda m: abs(a[m]))
        r["ok"], r["k"] = ok, k
        r["pred"] = {
            "P0": st.mean(maxes[m] + b[m] for m in maxes),
            "P1raw": maxes[best_raw],
            "P1": maxes[best_a] + b[best_a],
            "P2": st.mean(maxes[m] + b[m] + a[m] for m in maxes),
            "P3": st.mean(maxes[m] + b[m] + k * a[m] for m in maxes),
        }
        r["rank"] = None
        if ok and len(maxes) >= 5:
            xs = [abs(a[m]) for m in maxes]
            ys = [abs(r["actual_c"] - maxes[m] - b[m]) for m in maxes]
            rx, ry = np.argsort(np.argsort(xs)), np.argsort(np.argsort(ys))
            r["rank"] = float(np.corrcoef(rx, ry)[0, 1]) if np.std(rx) and np.std(ry) else None
        for m in maxes:
            if ok:
                kpool[T].append((day, a[m], r["actual_c"] - maxes[m] - b[m]))
            hist[(city, T, m)].append((day, r["actual_c"] - maxes[m], errs[m]))
    return [r for r in rows if r["ok"]]


def main():
    meta = json.load(open(os.path.join(S, "ph", "ph_meta.json")))
    z = np.load(os.path.join(S, "ph", "ph_series.npz"))
    buckets = defaultdict(dict)
    for m in meta:
        buckets[(m["city"], m["day"])][m["bucket"]] = (parse_bucket(m["bucket"]), m["token"], m["yes_won"])

    def mid(tok, t):
        k = f"t_{tok}"
        if k not in z.files:
            return None
        tt, pp = z[k], z[f"p_{tok}"]
        i = np.searchsorted(tt, t, side="right") - 1
        return None if i < 0 else float(pp[i])

    rows = build_rows()
    ev = add_predictors(rows)
    print(f"{len(rows)} city-day-times; with ≥{MIN_PRIOR} prior days for every model: {len(ev)} "
          f"({min(r['day'] for r in ev)}..{max(r['day'] for r in ev)}, {len({r['city'] for r in ev})} cities)")
    rk = [r["rank"] for r in ev if r["T"] == TIMES[0] and r["rank"] is not None]
    print(f"pre-check (T={TIMES[0]}): rank correlation across models of |morning anomaly| vs |max error|: "
          f"mean {np.mean(rk):+.3f} over {len(rk)} city-days (0 = picking the best morning model is a coin flip)")
    print(f"k fitted on previous days (last value): " + ", ".join(
        f"T={T}: {[r['k'] for r in sorted(ev, key=lambda r: r['day']) if r['T'] == T][-1]:.2f}" for T in TIMES))

    print("\nSTEP A — mean absolute error vs the settled max (°C) / exact hit of the rounded value")
    for label, cond in (("all days", lambda r: True), ("max after T", lambda r: r["after_T"]),
                        ("2–14 Nov", lambda r: r["day"].day <= 14), ("15–27 Nov", lambda r: r["day"].day > 14)):
        for T in TIMES:
            sub = [r for r in ev if r["T"] == T and cond(r)]
            if not sub:
                continue
            cells = []
            for p in PRED:
                err = st.mean(abs(r["pred"][p] - r["actual_c"]) for r in sub)
                hit = np.mean([whole(to_unit(r["pred"][p], r["unit"]), "C") == r["settled"] for r in sub])
                cells.append(f"{p} {err:.2f}/{hit:.0%}")
            print(f"  {label:12} T={T} n={len(sub):4}  " + "  ".join(cells))
    for T in TIMES:
        sub = [r for r in ev if r["T"] == T]
        for p in PRED[1:]:
            d = [abs(r["pred"][p] - r["actual_c"]) - abs(r["pred"]["P0"] - r["actual_c"]) for r in sub]
            a = tk.clustered_mean(d, [r["key"] for r in sub])
            b = tk.clustered_mean(d, [r["day"] for r in sub])
            print(f"  T={T} {p:5} − P0: {a['mean']:+.3f} °C  (t {a['t']:+.2f} by city-day, {b['t']:+.2f} by date; "
                  f"negative = closer than the models alone)")

    print("\nSTEP B — against the market (YES mid at T + 1 min; pay mid + 2¢; one entry per bucket)")
    resid = defaultdict(list)
    for r in sorted(ev, key=lambda r: r["day"]):
        r["sigma"] = {}
        for p in PRED:
            prev = [x[1] for x in resid[(p, r["T"])] if x[0] < r["day"]]
            r["sigma"][p] = max(0.5, float(np.std(prev))) if len(prev) >= 60 else None
        for p in PRED:
            resid[(p, r["T"])].append((r["day"], r["actual_c"] - r["pred"][p]))

    def bucket_p(mu, sd, lo, hi, unit, rm):
        f = (lambda v: (v - 32) * 5 / 9) if unit == "F" else (lambda v: v)
        cdf = lambda v: 0.5 * (1 + math.erf((f(v) - mu) / (sd * math.sqrt(2))))
        floor = rm - 0.5 if rm > -999 else -1e9
        lo_e, hi_e = max(lo - 0.5, floor), hi + 0.5
        if hi_e <= lo_e:
            return 0.0
        return max(0.0, cdf(hi_e) - cdf(lo_e)) / max(1e-9, 1 - cdf(floor))

    trades = defaultdict(list)
    calib = defaultdict(list)
    for r in ev:
        for (lo, hi), tok, won in buckets.get(r["key"], {}).values():
            if hi < r["rm"]:
                continue
            mp = mid(tok, r["tT"] + 60)
            if mp is None or not 0.02 <= mp <= 0.98:
                continue
            for p in PRED:
                if r["sigma"][p] is None:
                    continue
                pr = bucket_p(r["pred"][p], r["sigma"][p], lo, hi, r["unit"], r["rm"])
                calib[(p, r["T"])].append((pr, mp, won))
                for thr in (0.05, 0.10, 0.15):
                    if pr - mp >= thr:
                        v = won - (mp + 0.02)
                    elif mp - pr >= thr:
                        v = (1 - won) - (1 - mp + 0.02)
                    else:
                        continue
                    trades[(p, r["T"], thr)].append((v, r["key"], r["day"]))
    print(f"  calibration at T={TIMES[0]} (bucket probability band → model mean / market mean / actual win rate, n):")
    for p in ("P0", "P2", "P3"):
        c = calib[(p, TIMES[0])]
        cells = []
        for lo_b, hi_b in ((0, 0.1), (0.1, 0.3), (0.3, 0.6), (0.6, 1.01)):
            s = [x for x in c if lo_b <= x[0] < hi_b]
            if s:
                cells.append(f"{lo_b:.1f}–{min(hi_b, 1):.1f}: {np.mean([x[0] for x in s]):.2f}/"
                             f"{np.mean([x[1] for x in s]):.2f}/{np.mean([x[2] for x in s]):.2f} n{len(s)}")
        brier_m = np.mean([(x[0] - x[2]) ** 2 for x in c])
        brier_k = np.mean([(x[1] - x[2]) ** 2 for x in c])
        print(f"    {p}: " + " | ".join(cells) + f"   Brier model {brier_m:.4f} vs market {brier_k:.4f}")
    for T in TIMES:
        for thr in (0.05, 0.10, 0.15):
            cells = []
            for p in PRED:
                t = trades[(p, T, thr)]
                if len(t) < 10:
                    continue
                res = tk.clustered_mean([x[0] for x in t], [x[1] for x in t])
                h1 = [x[0] for x in t if x[2].day <= 14]
                h2 = [x[0] for x in t if x[2].day > 14]
                cells.append(f"{p} {100 * res['mean']:+.1f}¢ t{res['t']:+.1f} n{len(t)} "
                             f"[{100 * np.mean(h1) if h1 else float('nan'):+.0f}/{100 * np.mean(h2) if h2 else float('nan'):+.0f}]")
            print(f"  T={T} edge≥{int(thr * 100):2d}¢: " + " | ".join(cells))
    # The owner's frame (R-2026-11-30d): when the method says a bucket is clearly
    # more likely than its price — what did it say, what was the price, how often
    # did it win? At the mid, no spread cost.
    print("  success rate vs price (YES where method − mid ≥ 10¢): method says / mid / actually won, n")
    for T in TIMES:
        cells = []
        for p in ("P0", "P3"):
            s = [x for x in calib[(p, T)] if x[0] - x[1] >= 0.10]
            if s:
                cells.append(f"{p} {np.mean([x[0] for x in s]):.0%} / {np.mean([x[1] for x in s]):.0%} / "
                             f"{np.mean([x[2] for x in s]):.0%} n{len(s)}")
        print(f"    T={T}: " + " | ".join(cells))
    step_c(ev, buckets, mid, bucket_p, trades)


# The Forecaster's candidates, named in the design review before any result was seen.
STABLE = {"atlanta", "chicago", "toronto", "moscow", "munich", "milan", "mexico-city"}


def step_c(ev, buckets, mid, bucket_p, trades):
    print("\nSTEP C — where else the idea could hide")
    # C1 · the pre-registered inland / stable group
    for T in TIMES:
        sub = [r for r in ev if r["T"] == T and r["city"] in STABLE]
        cells = []
        for p in ("P1raw", "P1", "P3"):
            d = [abs(r["pred"][p] - r["actual_c"]) - abs(r["pred"]["P0"] - r["actual_c"]) for r in sub]
            a = tk.clustered_mean(d, [r["key"] for r in sub])
            cells.append(f"{p}−P0 {a['mean']:+.3f}°C t{a['t']:+.1f}")
        tr = [x for x in trades[("P3", T, 0.10)] if x[1][0] in STABLE]
        res = tk.clustered_mean([x[0] for x in tr], [x[1] for x in tr]) if len(tr) >= 10 else None
        print(f"  C1 stable group T={T} n={len(sub)}: " + ", ".join(cells)
              + (f"; P3 trades edge≥10¢ {100 * res['mean']:+.1f}¢ t{res['t']:+.1f} n{len(tr)}" if res else ""))
    # C2 · is the morning correction news to the market? sign(P3 − P0 bucket prob) × (won − mid)
    for T in TIMES:
        for thr in (0.03, 0.08):
            v, cl = [], []
            for r in ev:
                if r["T"] != T or r["sigma"]["P0"] is None or r["sigma"]["P3"] is None:
                    continue
                for (lo, hi), tok, won in buckets.get(r["key"], {}).values():
                    mp = mid(tok, r["tT"] + 60)
                    if hi < r["rm"] or mp is None or not 0.02 <= mp <= 0.98:
                        continue
                    x = (bucket_p(r["pred"]["P3"], r["sigma"]["P3"], lo, hi, r["unit"], r["rm"])
                         - bucket_p(r["pred"]["P0"], r["sigma"]["P0"], lo, hi, r["unit"], r["rm"]))
                    if abs(x) >= thr:
                        v.append(math.copysign(1, x) * (won - mp))
                        cl.append(r["key"])
            res = tk.clustered_mean(v, cl)
            print(f"  C2 T={T} morning moved the bucket ≥{int(thr * 100)} pts: price followed? "
                  f"{100 * res['mean']:+.1f}¢ t{res['t']:+.1f} n{len(v)} (0 = the market already had it)")
    # C3 · who names the winning bucket: the market's favourite vs the predictors' top bucket
    for T in TIMES:
        hits = defaultdict(list)
        for r in ev:
            if r["T"] != T:
                continue
            live = []
            for (lo, hi), tok, won in buckets.get(r["key"], {}).values():
                mp = mid(tok, r["tT"] + 60)
                if hi >= r["rm"] and mp is not None:
                    live.append((lo, hi, mp, won))
            if len(live) < 2 or not any(x[3] for x in live):
                continue
            pick = {"market": max(live, key=lambda x: x[2])}
            for p in ("P0", "P1raw", "P3"):
                if r["sigma"][p] is not None:
                    pick[p] = max(live, key=lambda x: bucket_p(r["pred"][p], r["sigma"][p], x[0], x[1], r["unit"], r["rm"]))
            for who, x in pick.items():
                hits[who].append(x[3])
                if r["city"] == "panama-city":
                    hits[who + "·Panama"].append(x[3])
        print(f"  C3 T={T} top bucket wins: " + ", ".join(
            f"{w} {np.mean(h):.0%} (n{len(h)})" for w, h in hits.items()))
    # C4 · per city, descriptive only — 48 slices, the largest |t| expected by chance is ~2.5
    print(f"  C4 per city at T={TIMES[-1]} (descriptive; max |t| by chance over {len(CITY) - 1} cities ≈ "
          f"{tk.expected_max_abs_t(len(CITY) - 1):.1f}): city n P1raw−P0 (t) P3−P0 (t)")
    out = []
    for city in sorted({r["city"] for r in ev}):
        sub = [r for r in ev if r["T"] == TIMES[-1] and r["city"] == city]
        if len(sub) < 8:
            continue
        cells = [city, len(sub)]
        for p in ("P1raw", "P3"):
            d = [abs(r["pred"][p] - r["actual_c"]) - abs(r["pred"]["P0"] - r["actual_c"]) for r in sub]
            sd = float(np.std(d, ddof=1)) or 1e-9
            cells += [float(np.mean(d)), float(np.mean(d)) / (sd / math.sqrt(len(d)))]
        out.append(cells)
    for c in sorted(out, key=lambda c: c[4]):
        print(f"    {c[0]:14} {c[1]:3}  {c[2]:+.2f} ({c[3]:+.1f})  {c[4]:+.2f} ({c[5]:+.1f})")


if __name__ == "__main__":
    main()
