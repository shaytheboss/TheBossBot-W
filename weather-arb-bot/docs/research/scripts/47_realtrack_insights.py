"""Everything the Real track CSV says — by city, confidence, hour, price, spread — and
how much of the city spread is luck (R-2026-12-04a).

The owner sees "very good cities and bad ones". With ~6 buys a city, much of that
is expected by chance even if every price were exactly right. So beside each cut
this script asks:

* **owner's frame:** the bot said X%, it won Y%, the price said Z%;
* **luck test for cities:** simulate the same buys 20,000 times with the market
  right (each city-day: at most one of its NO'd buckets is the max, with the
  probability its price says), and compare the spread of city P&L — how many
  cities as good/bad as the best/worst real ones appear by chance;
* **persistence:** do the cities that did well in the first half of the live
  period also do well in the second half — and in the shadow replay of
  1–21 November (dates the live file does not cover), same gates as `44_`?

    python -I 47_realtrack_insights.py <real-track.csv> [<shadow.csv>]
"""
import csv
import math
import os
import random
import sys
from collections import defaultdict
from importlib import import_module

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
m44 = import_module("44_realtrack_start_hour")


def num(x):
    return float(x.replace("¢", "").replace("+", "").replace("−", "-")) / 100


def load(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    out = []
    for r in rows:
        if r["Result"][:1] not in ("✅", "❌"):
            continue
        out.append(dict(city=r["City"], date=r["Event date"], day=(r["City"], r["Event date"]),
                        utc=r["Bought (UTC)"], lh=int(r["Local"][:2]), conf=float(r["Conf."].rstrip("%")) / 100,
                        cost=num(r["Price"]), bid=num(r["Bid"]), spread=num(r["Spread"]),
                        held=r["Regular bot already held"].startswith("📌"),
                        won=int(r["Result"].startswith("✅"))))
    return out


def stats(s):
    if not s:
        return None
    pnl = [b["won"] - b["cost"] for b in s]
    m, t = m44.clustered(pnl, [b["day"] for b in s])
    return dict(n=len(s), days=len({b["day"] for b in s}), won=sum(b["won"] for b in s) / len(s),
                said=sum(b["conf"] for b in s) / len(s), paid=sum(b["cost"] for b in s) / len(s), m=m, t=t,
                usd=5 * sum(pnl))


def row(label, s):
    r = stats(s)
    if not r:
        print(f"  {label:22} n=0")
        return
    t = f"{r['t']:+.2f}" if not math.isnan(r["t"]) else "  — "
    print(f"  {label:22} n{r['n']:4} ({r['days']:3} days)  bot said {r['said']:4.0%}  won {r['won']:4.0%}  "
          f"paid {100 * r['paid']:4.1f}¢  P&L {100 * r['m']:+5.1f}¢ (t {t})  5 sh {r['usd']:+7.2f}$")


def cuts(b):
    print(f"\nAll settled: event dates {min(x['date'] for x in b)}..{max(x['date'] for x in b)}")
    row("all", b)
    print("\nBy the bot's confidence:")
    for lo, hi in ((0.91, 0.93), (0.93, 0.95), (0.95, 0.97), (0.97, 1.01)):
        row(f"{lo:.0%}–{min(hi, 1) - 0.01:.0%}", [x for x in b if lo <= x["conf"] < hi])
    print("\nBy local hour of the buy:")
    for lo, hi, label in ((0, 1, "00:00–00:59"), (1, 6, "01–05"), (6, 8, "06–07"), (8, 10, "08–09"),
                          (10, 12, "10–11"), (12, 24, "12+"), (8, 24, "08:00 and later")):
        row(label, [x for x in b if lo <= x["lh"] < hi])
    print("\nBy price paid (NO cost):")
    for lo, hi in ((0, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 1.0)):
        row(f"{100 * lo:.0f}–{100 * hi:.0f}¢", [x for x in b if lo <= x["cost"] < hi])
    print("\nBy edge (bot's confidence − price):")
    for lo, hi in ((0.15, 0.2), (0.2, 0.25), (0.25, 0.3), (0.3, 0.46)):
        row(f"{100 * lo:.0f}–{100 * hi:.0f} points", [x for x in b if lo <= x["conf"] - x["cost"] < hi])
    print("\nBy spread:")
    for lo, hi in ((0, 0.03), (0.03, 0.06), (0.06, 0.11)):
        row(f"{100 * lo:.0f}–{100 * hi - 1:.0f}¢", [x for x in b if lo <= x["spread"] < hi - 1e-9])
    print("\nRegular bot already held the same bet (and the same split inside the hour bands):")
    row("yes", [x for x in b if x["held"]])
    row("no", [x for x in b if not x["held"]])
    for lo, hi, label in ((0, 1, "00:00–00:59"), (1, 8, "01–07"), (8, 24, "08+")):
        for h in (True, False):
            row(f"{label} held={'yes' if h else 'no'}", [x for x in b if lo <= x["lh"] < hi and x["held"] == h])
    print("\nBy event date:")
    for d in sorted({x["date"] for x in b}):
        row(d, [x for x in b if x["date"] == d])


def per_city(b):
    by = defaultdict(list)
    for x in b:
        by[x["city"]].append(x)
    print("\nBy city (sorted by 5-share $):")
    for c in sorted(by, key=lambda c: -sum(x["won"] - x["cost"] for x in by[c])):
        row(c, by[c])
    return by


def luck(b, by, sims=20000, seed=7):
    """The market-is-right simulation, kept per city-day (at most one NO of a day loses)."""
    days = defaultdict(list)
    for x in b:
        days[x["day"]].append(x)
    real = {c: 5 * sum(x["won"] - x["cost"] for x in v) for c, v in by.items()}
    best, worst = max(real.values()), min(real.values())
    sd_real = (sum((v - sum(real.values()) / len(real)) ** 2 for v in real.values()) / len(real)) ** 0.5
    rng = random.Random(seed)
    n_ge_best = n_le_worst = n_sd = 0
    tot = []
    for _ in range(sims):
        sim = defaultdict(float)
        for (c, _d), v in days.items():
            p = [1 - x["cost"] for x in v]  # the price's YES for each NO'd bucket
            s = sum(p)
            if s > 1:
                p = [q / s for q in p]
            u, acc, hit = rng.random(), 0.0, -1
            for i, q in enumerate(p):
                acc += q
                if u < acc:
                    hit = i
                    break
            for i, x in enumerate(v):
                sim[c] += 5 * ((0 if i == hit else 1) - x["cost"])
        vals = list(sim.values())
        mu = sum(vals) / len(vals)
        if (sum((v - mu) ** 2 for v in vals) / len(vals)) ** 0.5 >= sd_real:
            n_sd += 1
        n_ge_best += sum(v >= best for v in vals)
        n_le_worst += sum(v <= worst for v in vals)
        tot.append(sum(vals))
    print(f"\nLuck test ({sims} worlds where every price was exactly right, same buys):")
    print(f"  spread of city $ (sd): real {sd_real:.2f}$; a world spread as wide or wider: {n_sd / sims:.0%}")
    print(f"  best city {best:+.2f}$: cities that good per world by chance {n_ge_best / sims:.2f}; "
          f"worst city {worst:+.2f}$: that bad {n_le_worst / sims:.2f}")
    tot.sort()
    print(f"  total $: real {sum(real.values()):+.2f}; with the market right, 90% of worlds between "
          f"{tot[int(0.05 * sims)]:+.2f} and {tot[int(0.95 * sims)]:+.2f}")


def halves(b, by):
    dates = sorted({x["date"] for x in b})
    cut = dates[len(dates) // 2]
    a = {c: sum(x["won"] - x["cost"] for x in v if x["date"] < cut) for c, v in by.items()}
    z = {c: sum(x["won"] - x["cost"] for x in v if x["date"] >= cut) for c, v in by.items()}
    both = [c for c in by if any(x["date"] < cut for x in by[c]) and any(x["date"] >= cut for x in by[c])]
    r = corr([a[c] for c in both], [z[c] for c in both])
    top = sorted(both, key=lambda c: -a[c])[:len(both) // 3]
    bot = sorted(both, key=lambda c: a[c])[:len(both) // 3]
    print(f"\nPersistence inside the live file (first half < {cut} ≤ second half), {len(both)} cities in both:")
    print(f"  correlation of city P&L between halves: {r:+.2f}")
    print(f"  best third of the first half → second half {100 * sum(z[c] for c in top):+.0f}¢ in total; "
          f"worst third → {100 * sum(z[c] for c in bot):+.0f}¢")


def corr(x, y):
    n = len(x)
    if n < 3:
        return float("nan")
    mx, my = sum(x) / n, sum(y) / n
    sx = sum((a - mx) ** 2 for a in x) ** 0.5
    sy = sum((b - my) ** 2 for b in y) ** 0.5
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy) if sx and sy else float("nan")


def shadow_vs_live(shadow, by):
    import pandas as pd
    from zoneinfo import ZoneInfo
    d = pd.read_csv(shadow, usecols=["taken_at", "city", "event_date", "outcome_id", "model_p", "bid", "ask",
                                     "price_live", "won"])
    d = d[d.won.notna() & d.bid.notna() & d.ask.notna() & d.model_p.notna() & (d.price_live == 1)].copy()
    d = d[d.event_date < "2026-11-22"]  # dates the live file does not cover
    d["t"] = pd.to_datetime(d.taken_at, utc=True)
    tz = m44._tz_table()
    d["local_date"] = ""
    for c, g in d.groupby("city"):
        d.loc[g.index, "local_date"] = g.t.dt.tz_convert(ZoneInfo(tz[c])).dt.date.astype(str)
    d = d[d.local_date == d.event_date]
    d["no_cost"] = (1 - d.bid).round(4)
    d["conf"] = 1 - d.model_p
    d["edge"] = d.conf - d.no_cost
    q = d[(d.model_p < 0.5) & (d.conf.round(2) >= 0.91) & (d.ask - d.bid <= 0.10) & (d.edge >= 0.15)
          & (d.edge <= 0.45)].sort_values("t").drop_duplicates("outcome_id", keep="first")
    q = q.assign(pnl=(q.won == 0).astype(int) - q.no_cost)
    sb = [dict(day=(r.city, r.event_date), won=int(r.won == 0), cost=float(r.no_cost), conf=float(r.conf))
          for r in q.itertuples()]
    print(f"\nShadow replay 1–21 Nov, same gates from midnight — do the live cuts hold on other dates?")
    row("all", sb)
    for lo, hi in ((0, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 1.0)):
        row(f"paid {100 * lo:.0f}–{100 * hi:.0f}¢", [x for x in sb if lo <= x["cost"] < hi])
    for lo, hi in ((0.91, 0.93), (0.93, 0.95), (0.95, 0.97), (0.97, 1.01)):
        row(f"bot said {lo:.0%}–{min(hi, 1) - 0.01:.0%}", [x for x in sb if lo <= x["conf"] < hi])
    sh = q.groupby("city").pnl.agg(["sum", "count"])
    pairs = [(c, float(sh.loc[c, "sum"]), sum(x["won"] - x["cost"] for x in by[c])) for c in sh.index if c in by]
    r = corr([p[1] for p in pairs], [p[2] for p in pairs])
    print(f"\nShadow replay 1–21 Nov (same gates, from midnight; {int(sh['count'].sum())} buys) vs live 22.11+:")
    print(f"  {len(pairs)} cities in both; correlation of city P&L: {r:+.2f}")
    pairs.sort(key=lambda p: -p[1])
    k = len(pairs) // 3
    print(f"  best third in the shadow → live {100 * sum(p[2] for p in pairs[:k]):+.0f}¢; "
          f"worst third → live {100 * sum(p[2] for p in pairs[-k:]):+.0f}¢")
    print("  city            shadow 1–21.11        live 22.11+")
    for c, s, lv in pairs:
        print(f"  {c:14} {100 * s:+7.0f}¢ (n{int(sh.loc[c, 'count']):3})   "
              f"{100 * lv:+7.0f}¢ (n{len(by[c]):3})")


if __name__ == "__main__":
    buys = load(sys.argv[1])
    cuts(buys)
    by_city = per_city(buys)
    luck(buys, by_city)
    halves(buys, by_city)
    if len(sys.argv) > 2:
        shadow_vs_live(sys.argv[2], by_city)
