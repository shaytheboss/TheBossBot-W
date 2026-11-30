"""Are the models that are right about today's max also right through the day? (R-2026-11-30c)

The owner (30.11), on R-2026-11-30a: "every day X models are right and Y are
wrong — it makes sense that they are right or wrong through most of the day".
This measures that directly, hour by hour, and puts the market beside it.

For each city-day, the run each model had at 10:00 local (`38_`'s files; the same
run is scored at every hour — this is about persistence, not a trade):
  * the model's error at local hour h = mean(observed − forecast) over the
    routine METARs observed in [h, h+1), 07–16; its ANOMALY = minus the same
    model's mean error at that hour on the previous ≤ 14 days (≥ 5);
  * a model is RIGHT today when its max + its usual max bias (previous days)
    falls in the winning bucket (1 °C; 2 °F in the US) — days with a market only;
  * at each hour: rank correlation across models of |anomaly| with |max error|;
    how often the model that was closest at that hour is RIGHT, vs the one that
    was furthest, vs a model picked at random, vs the 7-model mean;
  * the market: how often the bucket with the highest YES mid at h:00 (among
    buckets not yet dead by the reports received) wins.

    python -I 41_model_right_all_day.py <DATA>
"""
import json
import os
import statistics as st
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from importlib import import_module
from zoneinfo import ZoneInfo

import numpy as np

S = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "team", "mispar"))
m16 = import_module("16_speci_settlement_check")
m38 = import_module("38_fetch_model_runs")
m39 = import_module("39_morning_model_error")
import stats_toolkit as tk  # noqa: E402

HOURS = range(7, 17)
DAYS = [date(2026, 11, 1) + timedelta(days=i) for i in range(27)]
PRIOR_DAYS, MIN_PRIOR = 14, 5


def reports(icao):
    out = []
    for x in json.load(open(os.path.join(S, "metar_rcpt", f"{icao}.json"))):
        raw = x.get("rawOb") or ""
        if raw.startswith("SPECI") or x.get("metarType") == "SPECI" or not x.get("receiptTime"):
            continue
        c, _ = m16.temp_c(raw)
        if c is not None:
            rc = datetime.fromisoformat(x["receiptTime"].replace(" ", "T").replace("Z", "")).replace(
                tzinfo=timezone.utc).timestamp()
            out.append((x["obsTime"], c, rc))
    return sorted(out)


def build():
    days = []
    for city, (icao, zone, unit) in sorted(m16.CITY.items()):
        if city == "hong-kong" or not os.path.isdir(os.path.join(S, "om_asof", icao)):
            continue
        tz, reps = ZoneInfo(zone), reports(icao)
        for day in DAYS:
            t0 = datetime(day.year, day.month, day.day, tzinfo=tz).timestamp()
            dreps = [r for r in reps if t0 <= r[0] < t0 + 86400]
            path = os.path.join(S, "om_asof", icao, m38.run_for(day, zone, 10).strftime("%Y%m%d%H") + ".json")
            if len(dreps) < 12 or not os.path.exists(path):
                continue
            per = {}
            for m, x in json.load(open(path)).items():
                ts = [datetime.fromisoformat(t).replace(tzinfo=timezone.utc).timestamp() for t in x["time"]]
                vals = [v for t, v in zip(ts, x["v"]) if v is not None and t0 <= t < t0 + 86400]
                if len(vals) < 12:
                    continue
                err = {}
                for h in HOURS:
                    e = [c - f for ot, c, _ in dreps
                         if t0 + h * 3600 <= ot < t0 + (h + 1) * 3600 and (f := m39.interp(ts, x["v"], ot)) is not None]
                    if e:
                        err[h] = st.mean(e)
                per[m] = (max(vals), err)
            days.append(dict(city=city, unit=unit, day=day, t0=t0, reps=dreps, per=per,
                             settled=max(m16.whole(c, unit) for _, c, _ in dreps),
                             actual=max(c for _, c, _ in dreps), key=(city, day.isoformat())))
    return days


def score(days):
    hist = defaultdict(list)          # (city, model) -> [(day, max err, {h: err})]
    out = []
    for d in sorted(days, key=lambda d: (d["day"], d["city"])):
        right, absmax, anom, adj = {}, {}, defaultdict(dict), {}
        for m, (mx, err) in d["per"].items():
            prev = [x for x in hist[(d["city"], m)] if d["day"] - timedelta(days=PRIOR_DAYS) <= x[0] < d["day"]]
            if len(prev) >= MIN_PRIOR:
                b = st.mean(x[1] for x in prev)
                adj[m] = mx + b
                right[m] = m16.whole(m39.to_unit(mx + b, d["unit"]), "C") == d["settled"]
                absmax[m] = abs(d["actual"] - mx - b)
                for h, e in err.items():
                    ph = [x[2][h] for x in prev if h in x[2]]
                    if len(ph) >= MIN_PRIOR:
                        anom[h][m] = e - st.mean(ph)
            hist[(d["city"], m)].append((d["day"], d["actual"] - mx, err))
        if len(right) >= 5:
            mean_right = m16.whole(m39.to_unit(st.mean(adj.values()), d["unit"]), "C") == d["settled"]
            d.update(right=right, absmax=absmax, anom=anom, mean_right=mean_right, adj=adj)
            out.append(d)
    return out


def main():
    meta = json.load(open(os.path.join(S, "ph", "ph_meta.json")))
    z = np.load(os.path.join(S, "ph", "ph_series.npz"))
    buckets = defaultdict(list)
    for x in meta:
        buckets[(x["city"], x["day"])].append((m16.parse_bucket(x["bucket"]), x["token"], x["yes_won"]))

    def mid(tok, t):
        k = f"t_{tok}"
        if k not in z.files:
            return None
        tt, pp = z[k], z[f"p_{tok}"]
        i = np.searchsorted(tt, t, side="right") - 1
        return None if i < 0 else float(pp[i])

    days = []
    for d in score(build()):
        win = [(lo, hi) for (lo, hi), _, won in buckets.get(d["key"], []) if won]
        if len(win) != 1:
            continue
        lo, hi = win[0]                    # RIGHT = inside the winning bucket (2 °F wide in the US), as the market is scored
        d["right"] = {m: lo <= m16.whole(m39.to_unit(d["adj"][m], d["unit"]), "C") <= hi for m in d["right"]}
        d["mean_right"] = lo <= m16.whole(m39.to_unit(st.mean(d["adj"].values()), d["unit"]), "C") <= hi
        days.append(d)
    print(f"{len(days)} city-days with ≥5 models and ≥{MIN_PRIOR} previous days "
          f"({min(d['day'] for d in days)}..{max(d['day'] for d in days)}); "
          f"models right per day: mean {np.mean([sum(d['right'].values()) for d in days]):.1f} of "
          f"{np.mean([len(d['right']) for d in days]):.1f}; the 7-model mean is right on "
          f"{np.mean([d['mean_right'] for d in days]):.0%}; days with no model right "
          f"{np.mean([not any(d['right'].values()) for d in days]):.0%}")
    print("hour | rank corr |anomaly| vs |max error| (t by date) | RIGHT: closest at h / furthest / random model "
          "| market favourite wins (n)")
    for h in HOURS:
        rk, best, worst, rnd, kd = [], [], [], [], []
        for d in days:
            a = {m: v for m, v in d["anom"][h].items() if m in d["right"]}
            if len(a) < 5:
                continue
            xs, ys = [abs(a[m]) for m in a], [d["absmax"][m] for m in a]
            rx, ry = np.argsort(np.argsort(xs)), np.argsort(np.argsort(ys))
            if np.std(rx) and np.std(ry):
                rk.append(float(np.corrcoef(rx, ry)[0, 1]))
                kd.append(d["day"])
            best.append(d["right"][min(a, key=lambda m: abs(a[m]))])
            worst.append(d["right"][max(a, key=lambda m: abs(a[m]))])
            rnd.append(np.mean([d["right"][m] for m in a]))
        fav = []
        for d in days:
            tT = d["t0"] + h * 3600
            rm = max((m16.whole(c, d["unit"]) for _, c, rc in d["reps"] if rc <= tT), default=-999)
            live = [(mid(tok, tT), won) for (lo, hi), tok, won in buckets.get(d["key"], []) if hi >= rm]
            live = [x for x in live if x[0] is not None]
            if len(live) >= 2 and any(w for _, w in live):
                fav.append(max(live)[1])
        r = tk.clustered_mean(rk, kd) if rk else {"mean": float("nan"), "t": float("nan")}
        print(f"  {h:02d} | {r['mean']:+.3f} (t {r['t']:+.1f}, n{len(rk)}) | {np.mean(best):.0%} / {np.mean(worst):.0%} / "
              f"{np.mean(rnd):.0%} | {np.mean(fav) if fav else float('nan'):.0%} ({len(fav)})")


if __name__ == "__main__":
    main()
