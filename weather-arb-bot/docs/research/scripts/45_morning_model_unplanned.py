"""The unplanned look after the pre-registered per-city test failed (R-2026-12-02a).

`43_ analyse` printed, beside the pre-registered group A, the cities outside it.
In summer those passed the group bar in both halves — a subgroup nobody named in
advance, and the opposite of what the Forecaster and Adama expected. This script
asks only whether that line is one city, one month or one cluster of dates, and
reprints all four groups (season × A/other) with errors clustered by DATE (cities
on the same day share weather and news, so city-day clusters can flatter).

It changes nothing in `43_`: the picks are the same rows (12:00 local, P3, ≥ 10
points from the YES mid, scored at the mid).

    python -I 45_morning_model_unplanned.py <ALL>     # the folder `43_ prepare` wrote
"""
import os
import sys
from collections import defaultdict
from importlib import import_module

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "team", "mispar"))
import stats_toolkit as tk  # noqa: E402


def cm(s, by):
    a = tk.clustered_mean([x["v"] for x in s], [by(x) for x in s])
    return a["mean"], a["t"]


def main(all_dir):
    m43 = import_module("43_per_city_morning_model")
    out = m43.picks(all_dir)  # note: resets sys.argv for 39_
    date_of = lambda x: x["day"]  # noqa: E731
    groups = {"summer": m43.SUMMER_A, "autumn": m43.AUTUMN_A}

    print("\nAll four groups, t clustered by city-day and by date:")
    for sea, grp in groups.items():
        for in_a in (True, False):
            for h in ("discovery", "confirmation"):
                s = [x for x in out if x["season"] == sea and (x["city"] in grp) == in_a and x["half"] == h]
                m, t1 = cm(s, lambda x: x["key"])
                _, t2 = cm(s, date_of)
                print(f"  {sea} {'A    ' if in_a else 'other'} {h:12} n{len(s):5} {100 * m:+5.1f}¢  "
                      f"t(city-day) {t1:+5.2f}  t(date) {t2:+5.2f}  at mid+2¢ {100 * (m - 0.02):+5.1f}¢")

    s = [x for x in out if x["season"] == "summer" and x["city"] not in m43.SUMMER_A]
    m, t = cm(s, date_of)
    yes = [x for x in s if x["yes"]]
    print(f"\nSummer, cities outside A, both halves: n{len(s)} {100 * m:+.1f}¢ t(date) {t:+.2f}; "
          f"YES {100 * np.mean([x['v'] for x in yes]):+.1f}¢ (n{len(yes)}), "
          f"NO {100 * np.mean([x['v'] for x in s if not x['yes']]):+.1f}¢ (n{len(s) - len(yes)})")

    print("\n  per city (sum of ¢/share, discovery / confirmation means):")
    by = defaultdict(list)
    for x in s:
        by[x["city"]].append(x)
    rows = []
    for c, q in by.items():
        d = [x["v"] for x in q if x["half"] == "discovery"]
        k = [x["v"] for x in q if x["half"] == "confirmation"]
        rows.append((sum(x["v"] for x in q), c, len(q), np.mean(d) if d else np.nan, np.mean(k) if k else np.nan))
    for sv, c, n, d, k in sorted(rows, reverse=True):
        print(f"    {c:14} n{n:4} sum {sv:+6.2f}  disc {100 * d:+6.1f}¢  conf {100 * k:+6.1f}¢")
    print(f"    {sum(r[0] > 0 for r in rows)} of {len(rows)} cities positive")

    print("\n  leave one city out (lowest t by date):")
    loo = sorted((cm([x for x in s if x["city"] != c], date_of)[1], c) for c in by)
    for t, c in loo[:3]:
        print(f"    without {c:14} t(date) {t:+.2f}")

    print("\n  by month:")
    for mo in (6, 7, 8):
        q = [x for x in s if x["day"].month == mo]
        m, t = cm(q, date_of)
        print(f"    {mo:02}: n{len(q):5} {100 * m:+.1f}¢ t(date) {t:+.2f}")

    print("\n  owner's frame, YES picks by market mid:")
    for lo, hi in ((0.02, .05), (.05, .1), (.1, .2), (.2, .4), (.4, .98)):
        q = [x for x in yes if lo <= x["mid"] < hi]
        if q:
            print(f"    mid {lo:.2f}–{hi:.2f}: n{len(q):4}  method says {np.mean([x['p'] for x in q]):4.0%}  "
                  f"won {np.mean([x['won'] for x in q]):4.0%}  mid {np.mean([x['mid'] for x in q]):4.0%}")


if __name__ == "__main__":
    main(sys.argv[1])
