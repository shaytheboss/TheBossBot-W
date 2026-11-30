"""The live nearby paper test from the dashboard CSV: at the mid vs at the ask, by spread, by city group (R-2026-11-30b).

Question (owner, 30.11, looking at Istanbul's rows): is there already something in
the nearby signal, and how do we learn from it? The +10m / +30m columns move the
MID; on a wide book that is mostly the bid catching up, not money.

City groups fixed before looking, from R-2026-11-29i (script `35_`: does a dead
bucket's price wait for the report?) — 'waits' should leave the nearby signal
room, 'falls' (someone there is already faster) should not.

    python -I 40_nearby_live_by_group.py csv <nearby-paper-YYYY-MM-DD.csv>   # the Nearby tab's export
    python -I 40_nearby_live_by_group.py replay <DATA>/nearby_by_city.json  # script 28_'s November replay
"""
import csv
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "team", "mispar"))
import stats_toolkit as tk  # noqa: E402

WAITS = {"munich", "london", "milan", "madrid", "tel-aviv", "istanbul", "ankara", "moscow", "singapore",
         "kuala-lumpur", "mexico-city", "manila", "karachi", "lucknow"}
FALLS = {"panama-city", "sao-paulo", "amsterdam", "taipei", "jeddah", "tokyo"}
GROUPS = ("waits", "falls", "US/other")


def group(city):
    c = city.lower().replace(" ", "-").replace("ã", "a")
    return "waits" if c in WAITS else "falls" if c in FALLS else "US/other"


def cents(s):
    return float(s.replace("¢", "").replace("+", "")) / 100 if s and s not in ("—", "-") else None


def line(label, s, key, cl="day"):
    a = tk.clustered_mean([key(r) for r in s], [r[cl] for r in s])
    return f"{label}: n{len(s)} → {100 * a['mean']:+.1f}¢ (t {a['t']:+.2f})"


def live(path):
    rows = []
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        ask, bid = cents(r["Ask"]), cents(r["Bid"])
        won = 1 if "Won" in r["Result"] else 0 if "Lost" in r["Result"] else None
        rows.append(dict(city=r["City"], day=r["Event date"], ask=ask, bid=bid, won=won, g=group(r["City"]),
                         mid=(ask + bid) / 2 if ask is not None and bid is not None else None,
                         buyable="✅" in r["Buyable"],
                         m30=cents(r.get("+30m")),            # exports before 30.11: the mid's move
                         a30=cents(r.get("Ask +30m"))))       # from 30.11: the ask's move
    st = [r for r in rows if r["won"] is not None and r["mid"] is not None]
    print(f"{len(rows)} signals, {len(st)} settled, won {sum(r['won'] for r in st)}")
    print("  " + line("all settled, won − mid", st, lambda r: r["won"] - r["mid"]))
    for k, lab in (("m30", "+30 min move of the mid (old exports)"), ("a30", "+30 min move of the ask")):
        m = [r for r in rows if r[k] is not None]
        if len(m) >= 3:
            print("  " + line(f"all, {lab}", m, lambda r, k=k: r[k]))
    for lab, f in (("spread ≤ 15¢", lambda r: r["ask"] - r["bid"] <= 0.15),
                   ("spread > 15¢", lambda r: r["ask"] - r["bid"] > 0.15)):
        s = [r for r in st if f(r)]
        print(f"  {lab}: " + line("won − mid", s, lambda r: r["won"] - r["mid"]) + " | "
              + line("won − ask", s, lambda r: r["won"] - r["ask"]))
    print("  " + line("buyable, won − ask", [r for r in st if r["buyable"]], lambda r: r["won"] - r["ask"]))
    s = [r for r in st if r["ask"] <= 0.92]
    print("  " + line("ask ≤ 92¢ (buyable or not), won − ask", s, lambda r: r["won"] - r["ask"]))
    for g in GROUPS:
        print("    " + line(g, [r for r in s if r["g"] == g], lambda r: r["won"] - r["ask"]))


def replay(path):
    t = json.load(open(path))
    print(f"November replay (script 28_, bought 5 min after the signal at the mid − 2¢): {len(t)} signals")
    for g in ("all",) + GROUPS:
        s = [x for x in t if g == "all" or group(x["city"]) == g]
        halves = [[x["pnl5"] for x in s if x["half"] == h] for h in ("2-13", "14-26")]
        print("  " + line(g, s, lambda x: x["pnl5"]) + f", won {int(sum(x['won'] for x in s))}; halves "
              + " / ".join(f"{100 * sum(v) / len(v):+.1f}¢ n{len(v)}" for v in halves if v))


if __name__ == "__main__":
    {"csv": live, "replay": replay}[sys.argv[1]](sys.argv[2])
