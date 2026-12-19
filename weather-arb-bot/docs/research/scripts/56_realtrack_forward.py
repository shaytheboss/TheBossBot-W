"""Real track, the new dates against what was written down before they existed
(R-2026-12-19c).

R-2026-12-04a/b looked at the Real track up to event date 4.12 and wrote down,
before any later data existed:

* eight cities "negative in both periods, to watch" (Munich, Busan, Qingdao,
  Chengdu, Wellington, Taipei, Milan, São Paulo);
* the 95–96% band as the one to follow (forward check, R-2026-12-04b);
* "regular bot did not already hold" looked better (+4.9¢ vs −6.8¢), not acted on;
* the 60–70¢ price band called noise.

This script scores each of those on the dates after the cut only (default event
date ≥ 2026-12-05), then the owner's cuts (confidence, local hour, price, city)
side by side in both periods, the city groups the Forecaster and Adama wrote down
for another question on physical grounds (R-2026-12-01b), the confidence × hour
cells, and the opposite trade (YES at 1 − NO bid).

P&L per share at the price the CSV paid, t clustered by city-day (as `47_`).

    python -I 56_realtrack_forward.py <real-track.csv> [cut-date]
"""
import os
import sys
from collections import defaultdict
from importlib import import_module

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
m47 = import_module("47_realtrack_insights")
m44 = m47.m44

WATCH = {"Munich", "Busan", "Qingdao", "Chengdu", "Wellington", "Taipei", "Milan", "São Paulo"}
BEST_04A = {"Lucknow", "Wuhan", "Helsinki"}
# R-2026-12-01b, written by the Forecaster and Adama before any data, for the morning-model test
AUTUMN_A = {"Amsterdam", "Ankara", "Atlanta", "Beijing", "Chengdu", "Chicago", "Guangzhou", "Helsinki",
            "London", "Lucknow", "Madrid", "Mexico City", "Moscow", "Paris", "Qingdao", "Seattle", "Taipei",
            "Toronto", "Warsaw", "Wuhan"}
DECOUPLES = {"Busan", "Cape Town", "Denver", "Houston", "Istanbul", "Jeddah", "Karachi", "Los Angeles",
             "Manila", "Miami", "New York", "Panama City", "San Francisco", "São Paulo", "Seoul", "Shanghai",
             "Shenzhen", "Tel Aviv", "Tokyo", "Wellington"}


def both(label, a, b, f):
    print(f" {label}")
    m47.row("   before", [x for x in a if f(x)])
    m47.row("   after", [x for x in b if f(x)])


def fade(label, s):
    """The opposite trade: YES at its ask, 1 − NO bid; it wins when the NO lost."""
    if not s:
        return
    pnl = [x["bid"] - x["won"] for x in s]
    m, t = m44.clustered(pnl, [x["day"] for x in s])
    print(f"  {label:22} n{len(s):4}  YES cost {100 * (1 - sum(x['bid'] for x in s) / len(s)):4.1f}¢  "
          f"YES won {1 - sum(x['won'] for x in s) / len(s):4.0%}  P&L {100 * m:+5.1f}¢ (t {t:+.2f})  "
          f"5 sh {5 * sum(pnl):+7.2f}$")


def main(path, cut):
    allb = m47.load(path)
    a = [x for x in allb if x["date"] < cut]
    b = [x for x in allb if x["date"] >= cut]
    print(f"Before = event dates < {cut} (what R-2026-12-04a saw, plus late settlements); after = ≥ {cut}.")
    m47.row("before", a)
    m47.row("after", b)
    m47.row("all", allb)
    print(f"  after: local hours {min(x['lh'] for x in b)}–{max(x['lh'] for x in b)}")

    by_b = defaultdict(list)
    for x in b:
        by_b[x["city"]].append(x)
    m47.luck(b, by_b)

    print("\n== Written down before the 'after' dates existed ==")
    print(" 95–96% (R-2026-12-04b's band):")
    m47.row("   after", [x for x in b if 0.95 <= x["conf"] < 0.97])
    print(" The eight cities to watch (R-2026-12-04a) vs the rest, after:")
    m47.row("   watch-list", [x for x in b if x["city"] in WATCH])
    m47.row("   all other cities", [x for x in b if x["city"] not in WATCH])
    print(" R-2026-12-04a's three best cities, after:")
    m47.row("   Lucknow, Wuhan, Helsinki", [x for x in b if x["city"] in BEST_04A])
    print(" Regular bot already held, after:")
    m47.row("   held", [x for x in b if x["held"]])
    m47.row("   not held", [x for x in b if not x["held"]])
    print(" 60–70¢ (called noise), after:")
    m47.row("   60–70¢", [x for x in b if 0.6 <= x["cost"] < 0.7])

    ca, cb = defaultdict(float), defaultdict(float)
    for x in a:
        ca[x["city"]] += x["won"] - x["cost"]
    for x in b:
        cb[x["city"]] += x["won"] - x["cost"]
    common = sorted(set(ca) & set(cb))
    r = m47.corr([ca[c] for c in common], [cb[c] for c in common])
    pos = [c for c in common if ca[c] > 0]
    neg = [c for c in common if ca[c] <= 0]
    print(f"\n City persistence, before → after ({len(common)} cities in both): correlation {r:+.2f}")
    m47.row("   cities > 0 before", [x for x in b if x["city"] in pos])
    m47.row("   cities ≤ 0 before", [x for x in b if x["city"] in neg])

    print("\n== City groups on physical grounds (R-2026-12-01b, written for another question) ==")
    both("Forecaster+Adama 'autumn A'", a, b, lambda x: x["city"] in AUTUMN_A)
    both("Adama 'decouples'", a, b, lambda x: x["city"] in DECOUPLES)
    both("neither list", a, b, lambda x: x["city"] not in AUTUMN_A | DECOUPLES)

    print("\n== The owner's cuts, before and after ==")
    for lo, hi in ((0.91, 0.93), (0.93, 0.95), (0.95, 0.97), (0.97, 1.01)):
        both(f"confidence {lo:.0%}–{min(hi, 1) - 0.01:.0%}", a, b, lambda x, lo=lo, hi=hi: lo <= x["conf"] < hi)
    for lo, hi, lab in ((8, 9, "08:00–08:59"), (9, 10, "09"), (10, 12, "10–11"), (12, 24, "12+")):
        both(f"local hour {lab}", a, b, lambda x, lo=lo, hi=hi: lo <= x["lh"] < hi)
    for lo, hi in ((0, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 1.0)):
        both(f"paid {100 * lo:.0f}–{100 * hi:.0f}¢", a, b, lambda x, lo=lo, hi=hi: lo <= x["cost"] < hi)
    for lo, hi in ((0, 0.03), (0.03, 0.06), (0.06, 0.2)):
        both(f"spread {100 * lo:.0f}–{100 * hi:.0f}¢", a, b, lambda x, lo=lo, hi=hi: lo <= x["spread"] < hi - 1e-9)

    print("\n== Confidence × local hour, after (cells ≥ 8 buys) ==")
    for clo, chi in ((0.91, 0.95), (0.95, 1.01)):
        for lo, hi, lab in ((8, 9, "08"), (9, 12, "09–11"), (12, 24, "12+")):
            s = [x for x in b if clo <= x["conf"] < chi and lo <= x["lh"] < hi]
            if len(s) >= 8:
                m47.row(f"{clo:.0%}+ & {lab}h", s)

    print("\n== The opposite trade (YES at 1 − NO bid) ==")
    fade("before", a)
    fade("after", b)
    fade("all", allb)

    print("\n== Cities, after, with before beside (≥ 5 buys after) ==")
    for c in sorted(by_b, key=lambda c: -cb[c]):
        if len(by_b[c]) >= 5:
            m47.row(f"{c} after", by_b[c])
            m47.row(f"{c} before", [x for x in a if x["city"] == c])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "2026-12-05")
