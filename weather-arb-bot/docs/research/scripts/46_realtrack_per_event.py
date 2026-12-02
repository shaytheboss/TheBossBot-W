"""Several Real track buys on the same city-day: what do the second and third add? (R-2026-12-02b)

Every Real track buy is a NO, and in a daily-max market exactly one bucket
resolves YES — so of k NOs bought on one city-day **at most one can lose**. The
k NOs together are one bet that the max is *not* in that set of buckets. This
script asks whether the extra buys on a city-day earn their place.

Two views, same as `44_`:

1. **live** — the owner's Real track CSV; city-days by number of buys; each buy
   by its order within its city-day (1st, 2nd, 3rd+); the policies "every buy",
   "first buy only", "at most two"; and, for days with 2+ buys, what the bot and
   the market said about "the max lands in one of these buckets".
2. **replay** — the shadow study under the Real track's gates (as `44_`), from
   the start hour 08:00: one buy per bucket at its first qualifying hour; the
   same splits on far more city-days.

P&L per share; t clustered by city-day (the buys of a day share one outcome).

    python -I 46_realtrack_per_event.py live <real-track.csv>
    python -I 46_realtrack_per_event.py replay <shadow.csv> [start_hour=8]
"""
import csv
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from importlib import import_module  # noqa: E402

m44 = import_module("44_realtrack_start_hour")


def report(buys):
    """buys: dicts with day (city, date), t (sortable), won (1 = the NO won), cost, conf."""
    by_day = defaultdict(list)
    for b in buys:
        by_day[b["day"]].append(b)
    for v in by_day.values():
        v.sort(key=lambda b: b["t"])
        for i, b in enumerate(v):
            b["order"] = i + 1
            b["k"] = len(v)
    two_losses = sum(1 for v in by_day.values() if sum(1 - b["won"] for b in v) > 1)
    print(f"  {len(buys)} buys on {len(by_day)} city-days; city-days with two or more losing NOs: {two_losses}")

    def line(label, s):
        m44.line(label, [b["won"] for b in s], [b["cost"] for b in s], [b["won"] - b["cost"] for b in s],
                 [b["day"] for b in s])

    print("\n  by number of buys on the city-day (every buy of those days):")
    for lo, hi, label in ((1, 1, "days with 1 buy"), (2, 2, "days with 2"), (3, 99, "days with 3+")):
        s = [b for b in buys if lo <= b["k"] <= hi]
        line(label, s)
        days = {b["day"] for b in s}
        if days:
            losing = sum(1 for d in days if any(not b["won"] for b in by_day[d]))
            day_pnl = sorted(sum(b["won"] - b["cost"] for b in by_day[d]) for d in days)
            print(f"  {'':18} {len(days)} days, {losing} with a loss ({losing / len(days):.0%}); "
                  f"day P&L worst {100 * day_pnl[0]:+.0f}¢, median {100 * day_pnl[len(day_pnl) // 2]:+.0f}¢")

    print("\n  by order within the city-day:")
    for lo, hi, label in ((1, 1, "1st buy"), (2, 2, "2nd buy"), (3, 99, "3rd+ buy")):
        line(label, [b for b in buys if lo <= b["order"] <= hi])

    print("\n  policies (same days, fewer buys):")
    line("every buy", buys)
    line("first buy only", [b for b in buys if b["order"] == 1])
    line("at most two", [b for b in buys if b["order"] <= 2])

    multi = [v for v in by_day.values() if len(v) >= 2]
    if multi:
        bot = sum(sum(1 - b["conf"] for b in v) for v in multi) / len(multi)
        mkt = sum(sum(1 - b["cost"] for b in v) for v in multi) / len(multi)
        hit = sum(1 for v in multi if any(not b["won"] for b in v)) / len(multi)
        print(f"\n  days with 2+ buys ({len(multi)}): 'the max lands in one of the NO'd buckets' — "
              f"bot said {bot:.0%}, the price said ≥{mkt:.0%}, happened {hit:.0%}")


def live(path):
    num = lambda x: float(x.replace("¢", "").replace("+", "").replace("−", "-")) / 100  # noqa: E731
    rows = [r for r in csv.DictReader(open(path, encoding="utf-8-sig")) if r["Result"][:1] in ("✅", "❌")]
    print(f"Real track live, settled: {len(rows)} (event dates {min(r['Event date'] for r in rows)}.."
          f"{max(r['Event date'] for r in rows)})")
    buys = [dict(day=(r["City"], r["Event date"]), t=r["Bought (UTC)"], won=int(r["Result"].startswith("✅")),
                 cost=num(r["Price"]), conf=float(r["Conf."].rstrip("%")) / 100) for r in rows]
    report(buys)
    print("\n  start 08:00 local only (the rule now live):")
    report([b for b, r in zip(buys, rows) if int(r["Local"][:2]) >= 8])


def replay(path, start=8):
    import pandas as pd
    from zoneinfo import ZoneInfo
    d = pd.read_csv(path, usecols=["taken_at", "city", "event_date", "market_id", "outcome_id", "model_p", "bid",
                                   "ask", "price_live", "won"])
    d = d[d.won.notna() & d.bid.notna() & d.ask.notna() & d.model_p.notna() & (d.price_live == 1)].copy()
    d["t"] = pd.to_datetime(d.taken_at, utc=True)
    tz = m44._tz_table()
    d["local_date"] = ""
    d["lh"] = 0.0
    for c, g in d.groupby("city"):
        lt = g.t.dt.tz_convert(ZoneInfo(tz[c]))
        d.loc[g.index, "local_date"] = lt.dt.date.astype(str)
        d.loc[g.index, "lh"] = lt.dt.hour + lt.dt.minute / 60
    d = d[(d.local_date == d.event_date) & (d.lh >= start)]
    d["no_cost"] = (1 - d.bid).round(4)
    d["conf"] = 1 - d.model_p
    d["edge"] = d.conf - d.no_cost
    q = d[(d.model_p < 0.5) & (d.conf.round(2) >= 0.91) & (d.ask - d.bid <= 0.10)
          & (d.edge >= 0.15) & (d.edge <= 0.45)].sort_values("t").drop_duplicates("outcome_id", keep="first")
    print(f"shadow replay from {start:02}:00 local: event dates {q.event_date.min()}..{q.event_date.max()}")
    buys = [dict(day=(r.city, r.event_date), t=r.t, won=int(r.won == 0), cost=float(r.no_cost), conf=float(r.conf))
            for r in q.itertuples()]
    report(buys)


if __name__ == "__main__":
    if sys.argv[1] == "live":
        live(sys.argv[2])
    else:
        replay(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 8)
