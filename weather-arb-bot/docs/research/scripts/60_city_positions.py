"""One city's positions export: is its record more than the price and luck? (R-2026-12-26a)

The owner exported the bot's positions for one city. For each settled NO this scores, at the
entry price (the ask), the record against what the price itself expected:

* won vs the price's own forecast (the sum of the entry prices), and the P&L per share with a
  t clustered by event date;
* the chance that a city whose every price is exactly right wins at least this often
  (Poisson-binomial, exact), and that chance across the ~45 cities the bot trades, since a city
  picked after looking at all of them is the best of ~45 draws;
* the same by month, and by how far ahead the position was opened.

    python3 60_city_positions.py <positions.csv> [n_cities=45]
"""
import csv
import math
import sys
from collections import defaultdict


def cents(x):
    return float(x.replace("¢", "")) / 100


def clustered(pnl, keys):
    n = len(pnl)
    m = sum(pnl) / n
    g = defaultdict(float)
    for p, k in zip(pnl, keys):
        g[k] += p - m
    G = len(g)
    se = math.sqrt(G / (G - 1) * sum(v * v for v in g.values())) / n if G > 1 else float("nan")
    return m, (m / se if se and se > 0 else float("nan"))


def tail(ps, k):
    """P(at least k wins) when trade i wins with probability ps[i] (Poisson-binomial)."""
    dist = [1.0]
    for p in ps:
        nxt = [0.0] * (len(dist) + 1)
        for j, q in enumerate(dist):
            nxt[j] += q * (1 - p)
            nxt[j + 1] += q * p
        dist = nxt
    return sum(dist[k:])


def line(label, rows):
    if not rows:
        return
    won = sum(r["won"] for r in rows)
    exp = sum(r["px"] for r in rows)
    pnl = [r["won"] - r["px"] for r in rows]
    m, t = clustered(pnl, [r["day"] for r in rows])
    print(f"  {label:22} n {len(rows):3}  won {won:3} ({won / len(rows):4.0%})  the price expected {exp:5.1f} "
          f"({exp / len(rows):4.0%})  P&L {100 * m:+5.1f}¢/share (t {t:+.2f})  5 sh {5 * sum(pnl):+7.2f}$")


def main(path, n_cities=45):
    rows = []
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        if r["Status"] not in ("win", "loss") or r["Side"] != "NO":
            continue
        rows.append(dict(day=r["Event date"], det=r["Detected"][:10], city=r["City"], px=cents(r["Entry"]),
                         won=int(r["Status"] == "win")))
    cities = sorted({r["city"] for r in rows})
    print(f"{len(rows)} settled NO positions, {', '.join(cities)}, event dates "
          f"{min(r['day'] for r in rows)}..{max(r['day'] for r in rows)}")
    line("all", rows)
    k = sum(r["won"] for r in rows)
    p1 = tail([r["px"] for r in rows], k)
    print(f"\n  if every entry price were exactly right: P(≥{k} wins) = {p1:.4f}")
    print(f"  picked as the best of ~{n_cities} cities: P(some city does this well) ≈ "
          f"{1 - (1 - p1) ** n_cities:.2f}")
    print("\nby month of the event:")
    for mth in sorted({r["day"][:7] for r in rows}):
        line(mth, [r for r in rows if r["day"][:7] == mth])
    print("\nby lead (event date − detection date):")
    from datetime import date
    for lab, lo, hi in (("same day", 0, 0), ("1 day ahead", 1, 1), ("2+ days ahead", 2, 9)):
        line(lab, [r for r in rows if lo <= (date.fromisoformat(r["day"]) - date.fromisoformat(r["det"])).days <= hi])


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 45)
