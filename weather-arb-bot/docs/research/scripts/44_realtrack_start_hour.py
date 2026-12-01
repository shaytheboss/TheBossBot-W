"""Would the Real track do better if its alerts started at 06:00 local instead of midnight? (R-2026-12-01c)

Two views:

1. **live** — the owner's Real track CSV, split by the local hour of the buy;
   P&L per share clustered by event (city, date).
2. **replay** — the shadow study (hourly snapshot of every bucket), with the Real
   track's own gates: event day in the city's calendar, NO side, alpha's NO
   confidence ≥ 91%, spread ≤ 10¢, edge (confidence − NO cost) 15–45¢; one buy per
   bucket, at the first qualifying hour at or after the start hour. Starting
   later is not the same as deleting the early rows: a bucket skipped at
   midnight can still qualify later, at a later price — the replay prices that.
   Hourly snapshots, so a coarser clock than the live scan.

    python -I 44_realtrack_start_hour.py live <real-track.csv>
    python -I 44_realtrack_start_hour.py replay <shadow.csv>
"""
import csv
import math
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def clustered(pnl, keys):
    """Mean and t with errors clustered by key (an event or a market)."""
    n = len(pnl)
    if n < 2:
        return (pnl[0] if pnl else float("nan")), float("nan")
    m = sum(pnl) / n
    g = defaultdict(float)
    for p, k in zip(pnl, keys):
        g[k] += p - m
    G = len(g)
    if G < 2:
        return m, float("nan")
    se = math.sqrt(G / (G - 1) * sum(v * v for v in g.values())) / n
    return m, (m / se if se > 0 else float("nan"))


def line(label, won, price, pnl, keys):
    if not pnl:
        print(f"  {label:18} n=0")
        return
    m, t = clustered(pnl, keys)
    print(f"  {label:18} n{len(pnl):5}  won {sum(won) / len(won):5.1%}  paid {100 * sum(price) / len(price):5.1f}¢  "
          f"P&L {100 * m:+5.1f}¢/share (t {t:+.2f}, {len(set(keys))} events)  5 sh: {5 * sum(pnl):+7.2f}$")


def live(path):
    num = lambda x: float(x.replace("¢", "").replace("+", "").replace("−", "-")) / 100  # noqa: E731
    rows = [r for r in csv.DictReader(open(path, encoding="utf-8-sig")) if r["Result"][:1] in ("✅", "❌")]
    print(f"Real track, settled buys: {len(rows)} (event dates {min(r['Event date'] for r in rows)}.."
          f"{max(r['Event date'] for r in rows)})")
    bands = [("00:00–00:59", 0, 1), ("01:00–05:59", 1, 6), ("06:00–08:59", 6, 9), ("09:00–11:59", 9, 12),
             ("12:00+", 12, 24), ("before 06:00", 0, 6), ("06:00 and after", 6, 24)]
    for label, lo, hi in bands:
        s = [r for r in rows if lo <= int(r["Local"][:2]) < hi]
        line(label, [r["Result"].startswith("✅") for r in s], [num(r["Price"]) for r in s],
             [num(r["P&L / share"]) for r in s], [(r["City"], r["Event date"]) for r in s])


def replay(path):
    import pandas as pd
    from zoneinfo import ZoneInfo
    d = pd.read_csv(path, usecols=["taken_at", "city", "event_date", "market_id", "outcome_id", "local_hour",
                                   "model_p", "bid", "ask", "price_live", "won"])
    d = d[d.won.notna() & d.bid.notna() & d.ask.notna() & d.model_p.notna() & (d.price_live == 1)].copy()
    d["t"] = pd.to_datetime(d.taken_at, utc=True)
    TZ = _tz_table()
    d["local_date"] = ""
    d["lh"] = 0.0
    for c, g in d.groupby("city"):
        lt = g.t.dt.tz_convert(ZoneInfo(TZ[c]))
        d.loc[g.index, "local_date"] = lt.dt.date.astype(str)
        d.loc[g.index, "lh"] = lt.dt.hour + lt.dt.minute / 60
    d = d[d.local_date == d.event_date]
    d["no_cost"] = (1 - d.bid).round(4)
    d["conf"] = 1 - d.model_p
    d["edge"] = d.conf - d.no_cost
    q = d[(d.model_p < 0.5) & (d.conf.round(2) >= 0.91) & (d.ask - d.bid <= 0.10)
          & (d.edge >= 0.15) & (d.edge <= 0.45)].sort_values("t")
    q = q.assign(no_won=(q.won == 0).astype(int))
    print(f"shadow replay: {q.market_id.nunique()} markets with a qualifying hour, event dates "
          f"{q.event_date.min()}..{q.event_date.max()}")
    for start in (0, 6, 8, 9):
        e = q[q.lh >= start].drop_duplicates("outcome_id", keep="first")
        line(f"start {start:02}:00", list(e.no_won), list(e.no_cost), list(e.no_won - e.no_cost), list(e.market_id))
    base = q.drop_duplicates("outcome_id", keep="first")
    for cut in (6, 8):
        early = base[base.lh < cut]
        later = q[(q.lh >= cut) & q.outcome_id.isin(early.outcome_id)].drop_duplicates("outcome_id", keep="first")
        print(f"\n  first qualified before {cut:02}:00: {len(early)} buckets; {len(later)} of them qualify again "
              f"from {cut:02}:00 (the rest are never bought)")
        line(f"  those, at 00–{cut:02}", list(early.no_won), list(early.no_cost), list(early.no_won - early.no_cost),
             list(early.market_id))
        lat = early[early.outcome_id.isin(later.outcome_id)]
        gone = early[~early.outcome_id.isin(later.outcome_id)]
        line(f"  same, at 00–{cut:02}", list(lat.no_won), list(lat.no_cost), list(lat.no_won - lat.no_cost),
             list(lat.market_id))
        line(f"  same, from {cut:02}", list(later.no_won), list(later.no_cost), list(later.no_won - later.no_cost),
             list(later.market_id))
        line("  never again", list(gone.no_won), list(gone.no_cost), list(gone.no_won - gone.no_cost),
             list(gone.market_id))


def _tz_table():
    src = open(os.path.join(HERE, "02_shadow_alpha_filter.py")).read()
    start = src.index("TZ = {")
    end = src.index("}", start) + 1
    ns = {}
    exec(src[start:end], ns)  # the table only — 02_ runs its analysis on import
    return ns["TZ"]


if __name__ == "__main__":
    {"live": live, "replay": replay}[sys.argv[1]](sys.argv[2])
