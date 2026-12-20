"""Tokyo: is a dead bucket still mispriced after JMA's AMeDAS Haneda reading is out? (R-2026-12-20a)

R-2026-12-19b found that JMA publishes each 10-minute AMeDAS slot ~6.8 min after its time, that
JMA has a station at the airport (AMeDAS 羽田 Haneda, past-data block 0371), and that a Tokyo
wallet trades just after that minute. Tokyo settles on RJTT's routine METAR (whole °C).

Modes:

    python -I 57_tokyo_amedas.py fetch  <OUT> <YYYY-MM-DD> <YYYY-MM-DD>   # JMA past data → OUT/haneda.csv
    python -I 57_tokyo_amedas.py stage1 <OUT> <RJTT.json>                 # accuracy against the METAR
    python -I 57_tokyo_amedas.py stage2 <OUT> <RJTT.json> <ph dir>        # the trade, pre-registered
    python -I 57_tokyo_amedas.py timing <OUT> <RJTT.json> <ph dir>        # price path around the reading
    python -I 57_tokyo_amedas.py above  <OUT> <RJTT.json> <ph dir>        # YES on the buckets above, sold
                                                                          # before the next report (R-2026-12-20b)
    python -I 57_tokyo_amedas.py fills  <OUT> <RJTT.json> <gamma dir> <trades dir>   # real fills, not mids
                                                                          # (R-2026-12-20c); fetches missing
                                                                          # trade lists from data-api v2
    python -I 57_tokyo_amedas.py peaks  <OUT>                             # when the day's max is reached

`fetch` reads www.data.jma.go.jp/stats/etrn (one page per day, 1.5 s apart). `RJTT.json` is a
list of aviationweather METARs (obsTime, receiptTime, rawOb), as `54_`'s metar_rcpt. The ph dir
holds `04_`'s minute prices (ph_meta.json, ph_series.npz).

Stage 2 rule (fixed in R-2026-12-20a before any price was looked at):
  * a bucket "T°C" (or "T°C or below") is dead once RJTT's METAR max reaches T+1, i.e. once the
    sensor reaches T+0.5. AMeDAS trigger: the day's running Haneda 10-minute maximum reaches
    T + 0.5 + m, with no offset — stage 1 found the METAR equal to the AMeDAS reading at the same
    minute rounded half up in 1,345 of 1,345 November reports (same sensor). The first draft
    said "corrected by stage 1's median offset"; it was changed after stage 1 and before any
    price was read. m = 0.5 °C is the main margin; m = 0 and m = 1.0 are reported beside it;
  * entry at slot time + 8 min (published at +6.6–7.0, one minute to act); only while the
    bucket's YES mid is ≥ 5¢ and before the METAR that kills it is received;
  * a NO at that minute's YES mid, scored at mid + 2¢ and mid + 3¢ (taking costs 2–3.5¢, §1 item 2);
    one entry per bucket; t clustered by day;
  * pass: mean ≥ +2¢ at mid + 3¢ with t ≥ 2, in November and again in December on its own.
"""
import csv
import html
import json
import math
import os
import re
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
URL = ("https://www.data.jma.go.jp/stats/etrn/view/10min_a1.php?prec_no=44&block_no=0371"
       "&year={y}&month={m}&day={d}&view=")
ROW = re.compile(r'<tr class="mtx" style="text-align:right;"><td style="white-space:nowrap">(\d\d):(\d\d)</td>'
                 r'<td[^>]*>([^<]*)</td><td[^>]*>([^<]*)</td>')


def fetch(out, start, end):
    import httpx
    os.makedirs(os.path.join(out, "raw"), exist_ok=True)
    rows = []
    d = date.fromisoformat(start)
    with httpx.Client(timeout=30, headers={"User-Agent": "research-script"}) as c:
        while d <= date.fromisoformat(end):
            p = os.path.join(out, "raw", f"{d:%Y%m%d}.html")
            if not os.path.exists(p):
                r = c.get(URL.format(y=d.year, m=d.month, d=d.day))
                r.raise_for_status()
                open(p, "w", encoding="utf-8").write(r.text)
                time.sleep(1.5)
            for hh, mm, _rain, temp in ROW.findall(open(p, encoding="utf-8").read()):
                t = datetime(d.year, d.month, d.day, tzinfo=JST) + timedelta(hours=int(hh), minutes=int(mm))
                v = html.unescape(temp).strip().rstrip(")]").strip()
                try:
                    rows.append((int(t.timestamp()), float(v)))
                except ValueError:
                    pass
            d += timedelta(days=1)
    with open(os.path.join(out, "haneda.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ts", "temp"])
        w.writerows(sorted(set(rows)))
    print(f"{len(rows)} readings, {start}..{end} → {out}/haneda.csv")


def load_haneda(out):
    return {int(r["ts"]): float(r["temp"]) for r in csv.DictReader(open(os.path.join(out, "haneda.csv")))}


TEMP = re.compile(r" (M?\d\d)/(M?\d\d|//) ")


def metar_t(raw):
    m = TEMP.search(raw)
    if not m:
        return None
    s = m.group(1)
    return -int(s[1:]) if s.startswith("M") else int(s)


def load_metars(path):
    out = []
    for x in json.load(open(path)):
        if x.get("metarType", "METAR") != "METAR":
            continue
        t = metar_t(x["rawOb"])
        if t is None:
            continue
        rc = datetime.fromisoformat(x["receiptTime"].replace("Z", "+00:00")).timestamp()
        out.append(dict(obs=int(x["obsTime"]), rc=rc, t=t))
    return sorted({m["obs"]: m for m in out}.values(), key=lambda m: m["obs"])


def jday(ts):
    return datetime.fromtimestamp(ts, JST).date().isoformat()


def stage1(out, metar_path):
    import statistics as st
    h = load_haneda(out)
    ms = [m for m in load_metars(metar_path) if m["obs"] in h]
    d = [m["t"] - h[m["obs"]] for m in ms]
    print(f"{len(ms)} METARs with a Haneda reading at the same minute")
    print(f"  METAR − AMeDAS: median {st.median(d):+.2f} °C, mean {st.mean(d):+.2f}, sd {st.pstdev(d):.2f}")
    print(f"  rounded AMeDAS (+ median offset) equals the METAR: "
          f"{sum(round(h[m['obs']] + st.median(d) + 1e-9) == m['t'] for m in ms) / len(ms):.0%}; "
          f"raw rounding: {sum(math.floor(h[m['obs']] + 0.5) == m['t'] for m in ms) / len(ms):.0%}")
    byday_m, byday_h = defaultdict(list), defaultdict(list)
    for m in load_metars(metar_path):
        byday_m[jday(m["obs"])].append(m["t"])
    for ts, v in h.items():
        byday_h[jday(ts - 1)].append(v)  # "24:00" belongs to the day before
    days = sorted(set(byday_m) & set(byday_h))
    days = [x for x in days if len(byday_h[x]) >= 140 and len(byday_m[x]) >= 44]
    dm = [max(byday_m[x]) - max(byday_h[x]) for x in days]
    print(f"  daily max, {len(days)} days: METAR max − AMeDAS 10-min max: median {st.median(dm):+.2f}, "
          f"sd {st.pstdev(dm):.2f}; floor(AMeDAS max + 0.5) = METAR max on "
          f"{sum(math.floor(max(byday_h[x]) + 0.5) == max(byday_m[x]) for x in days)} of {len(days)} days")
    return st.median(d)


def bucket_range(label):
    """'14°C' → (14, 14); '13°C or below' → (None, 13); '22°C or higher' → (22, None)."""
    n = int(re.search(r"-?\d+", label).group())
    if "below" in label or "lower" in label:
        return None, n
    if "higher" in label or "above" in label:
        return n, None
    return n, n


def stage2(out, metar_path, ph_dir):
    import numpy as np
    stage1(out, metar_path)
    off = 0.0  # same sensor: the METAR is the AMeDAS reading rounded half up (stage 1)
    h = load_haneda(out)
    metars = load_metars(metar_path)
    meta = [x for x in json.load(open(os.path.join(ph_dir, "ph_meta.json"))) if x["city"] == "tokyo"]
    z = np.load(os.path.join(ph_dir, "ph_series.npz"))
    print(f"\nStage 2: {len(meta)} Tokyo buckets, {len({x['day'] for x in meta})} days, offset {off:+.2f} °C")
    for m_ in (0.5, 0.0, 1.0):
        res = []
        for x in meta:
            k = f"t_{x['token']}"
            lo, hi = bucket_range(x["bucket"])
            if hi is None or k not in z.files:
                continue
            tt, pp = z[k], z[f"p_{x['token']}"]
            day = x["day"]
            slots = sorted(ts for ts in h if jday(ts - 1) == day)
            kill = next((m for m in metars if jday(m["obs"]) == day and m["t"] >= hi + 1), None)
            run = -99.0
            for ts in slots:
                run = max(run, h[ts] + off)
                if run < hi + 0.5 + m_:
                    continue
                entry = ts + 8 * 60
                if kill is not None and kill["rc"] <= entry:
                    break  # the METAR already told everyone
                i = np.searchsorted(tt, entry)
                if i >= len(tt) or tt[i] - entry > 300:
                    break
                yes = float(pp[i])
                if yes < 0.05:
                    break
                res.append(dict(day=day, yes=yes, won=int(not x["yes_won"]),
                                lead=(kill["rc"] - entry) / 60 if kill else None))
                break
        print(f"\n margin m = {m_:.1f} °C: {len(res)} entries on {len({r['day'] for r in res})} days")
        if not res:
            continue
        print(f"  NO won {sum(r['won'] for r in res)}/{len(res)}; YES mid at entry: median "
              f"{sorted(r['yes'] for r in res)[len(res) // 2]:.3f}")
        leads = [r["lead"] for r in res if r["lead"] is not None]
        if leads:
            print(f"  minutes from entry to the killing METAR's receipt: median {sorted(leads)[len(leads) // 2]:.1f}")
        for cost in (0.0, 0.02, 0.03):
            pnl = [r["won"] - (1 - r["yes"] + cost) for r in res]
            mean, t = clustered(pnl, [r["day"] for r in res])
            print(f"  at mid + {100 * cost:.0f}¢: {100 * mean:+.1f}¢/share (t {t:+.2f})")


def timing(out, metar_path, ph_dir):
    """Descriptive, selected on outcome: for buckets that died, the YES mid around the first
    AMeDAS reading ≥ T+0.5 (published at slot + 6.8 min) and the killing METAR."""
    import numpy as np
    h = load_haneda(out)
    metars = load_metars(metar_path)
    meta = [x for x in json.load(open(os.path.join(ph_dir, "ph_meta.json"))) if x["city"] == "tokyo"]
    z = np.load(os.path.join(ph_dir, "ph_series.npz"))
    print("day        bucket  slot     YES pub−15  at pub  pub+2  <5¢ at (min from pub)  METAR obs / receipt")
    for x in sorted(meta, key=lambda x: x["day"]):
        k = f"t_{x['token']}"
        lo, hi = bucket_range(x["bucket"])
        if hi is None or k not in z.files or x["yes_won"]:
            continue
        tt, pp = z[k], z[f"p_{x['token']}"]
        day = x["day"]
        first = next((ts for ts in sorted(t for t in h if jday(t - 1) == day) if h[ts] >= hi + 0.5), None)
        kill = next((m for m in metars if jday(m["obs"]) == day and m["t"] >= hi + 1), None)
        if first is None or kill is None:
            continue
        pub = first + 6.8 * 60

        def yes_at(t, tt=tt, pp=pp):
            i = np.searchsorted(tt, t)
            return float(pp[i]) if i < len(tt) and tt[i] - t < 300 else float("nan")
        if not yes_at(pub - 900) >= 0.05:
            continue
        i0 = np.searchsorted(tt, pub - 900)
        coll = next(((tt[i] - pub) / 60 for i in range(i0, len(tt)) if pp[i] < 0.05), float("nan"))
        mm = (first // 60) % 60
        print(f"{day} {x['bucket']:>8}  :{mm:02d} {'between' if mm % 30 else 'METAR  '}  {yes_at(pub - 900):5.2f}  "
              f"{yes_at(pub):6.2f}  {yes_at(pub + 120):5.2f}  {coll:+6.1f}  "
              f"{(kill['obs'] - pub) / 60:+6.1f} / {(kill['rc'] - pub) / 60:+6.1f}")


def above(out, metar_path, ph_dir):
    """R-2026-12-20b (pre-registered): when an AMeDAS reading shows a rounded value V above every
    report so far, buy YES on bucket V (main) and V+1 at slot + 8 min; sell at the next routine
    METAR's observation minute (main), at that obs + 3 min, or at entry + 10 min. P&L = mid out −
    mid in − round-trip cost (4¢ main; 0 and 6¢ beside). Entry only at YES mid 5–90¢."""
    import numpy as np
    h = load_haneda(out)
    metars = load_metars(metar_path)
    meta = [x for x in json.load(open(os.path.join(ph_dir, "ph_meta.json"))) if x["city"] == "tokyo"]
    z = np.load(os.path.join(ph_dir, "ph_series.npz"))
    books = defaultdict(dict)  # day → {(lo, hi): (tt, pp)}
    for x in meta:
        k = f"t_{x['token']}"
        if k in z.files:
            books[x["day"]][bucket_range(x["bucket"])] = (z[k], z[f"p_{x['token']}"])

    def find(day, v):
        for (lo, hi), s in books[day].items():
            if (lo is None or v >= lo) and (hi is None or v <= hi):
                return s
        return None

    def mid_at(s, t):
        i = np.searchsorted(s[0], t)
        return float(s[1][i]) if i < len(s[0]) and s[0][i] - t < 300 else None

    res = defaultdict(list)  # (slot kind, which bucket, exit) → trades
    for day in sorted(books):
        slots = sorted(ts for ts in h if jday(ts - 1) == day)
        day_m = [m for m in metars if jday(m["obs"]) == day]
        run, seen = -99.0, set()
        for ts in slots:
            run = max(run, h[ts])
            v = math.floor(run + 0.5)
            known = max((m["t"] for m in day_m if m["obs"] <= ts), default=-99)
            if v <= known:
                continue
            kind = "between" if (ts // 60) % 30 else "METAR slot"
            nxt = next((m for m in day_m if m["obs"] > ts), None)
            entry = ts + 8 * 60
            for which, vv in (("V", v), ("V+1", v + 1)):
                if (day, vv) in seen:
                    continue
                s = find(day, vv)
                if s is None:
                    continue
                p0 = mid_at(s, entry)
                if p0 is None or not 0.05 <= p0 <= 0.90:
                    continue
                seen.add((day, vv))
                exits = {"entry + 10 min": entry + 600}
                if nxt is not None and nxt["obs"] > entry:
                    exits["next METAR obs"] = nxt["obs"]
                    exits["next METAR obs + 3 min"] = nxt["obs"] + 180
                for ex, te in exits.items():
                    p1 = mid_at(s, te)
                    if p1 is not None:
                        res[(kind, which, ex)].append(dict(day=day, d=p1 - p0, p0=p0))
    for key in sorted(res):
        r = res[key]
        print(f"\n{key[0]:10} bucket {key[1]:4} exit at {key[2]}: {len(r)} trades on {len({x['day'] for x in r})} days,"
              f" YES mid in: median {sorted(x['p0'] for x in r)[len(r) // 2]:.2f}")
        for cost in (0.0, 0.04, 0.06):
            m, t = clustered([x["d"] - cost for x in r], [x["day"] for x in r])
            print(f"   round trip {100 * cost:.0f}¢: {100 * m:+5.1f}¢/share (t {t:+.2f})")


def tokyo_markets(gamma_dir):
    """Tokyo buckets from `54_`'s stored gamma events: day → [dict(label, range, yes, won, cid, fees)]."""
    import glob
    out = defaultdict(list)
    for f in glob.glob(os.path.join(gamma_dir, "closed_*.json")):
        for e in json.load(open(f)) or []:
            if not isinstance(e, dict) or "highest-temperature-in-tokyo-on-" not in e.get("slug", ""):
                continue
            day = datetime.strptime(e["slug"].rsplit("-on-", 1)[1], "%B-%d-%Y").date().isoformat()
            for m in e.get("markets", []):
                try:
                    toks, pr = json.loads(m["clobTokenIds"]), json.loads(m["outcomePrices"])
                    yi = [o.lower() for o in json.loads(m["outcomes"])].index("yes")
                except (KeyError, ValueError, TypeError):
                    continue
                out[day].append(dict(label=m.get("groupItemTitle") or "", range=bucket_range(m.get("groupItemTitle")
                                     or "0"), yes=toks[yi], won=float(pr[yi]) >= 0.99, cid=m["conditionId"],
                                     fees=m.get("feesEnabled")))
    return out


def yes_side(t, yes_token):
    """A taker trade as (YES-equivalent price, +1 buys YES / −1 sells YES)."""
    if t.get("token_id") == yes_token:
        return t["price"], (1 if t.get("side") == "BUY" else -1)
    return 1 - t["price"], (-1 if t.get("side") == "BUY" else 1)


def get_trades(cid, trades_dir):
    """data-api v2 trades of one market, cached as `32_` does (up to 5,000)."""
    p = os.path.join(trades_dir, cid[:18] + ".json")
    if os.path.exists(p):
        return json.load(open(p))
    import httpx
    rows, cursor = [], None
    with httpx.Client(timeout=30) as cl:
        for _ in range(5):
            params = {"condition_id": cid, "limit": 1000}
            if cursor:
                params["cursor"] = cursor
            r = cl.get("https://data-api.polymarket.com/v2/trades", params=params)
            if r.status_code != 200:
                return rows  # not cached: try again next run
            j = r.json()
            rows += j.get("data", [])
            cursor = j.get("next_cursor")
            if len(j.get("data", [])) < 1000 or not cursor:
                break
            time.sleep(0.1)
    json.dump(rows, open(p, "w"))
    time.sleep(0.1)
    return rows


def fills(out, metar_path, gamma_dir, trades_dir):
    """Real taker fills, not mids, on every bucket an in-between AMeDAS reading put over the line
    before the METAR (missing trade lists are fetched, so buckets that did NOT die are in too):
    (1) NO bought / YES sold by window around the reading's publication and what those fills made;
    (2) the rule at real prices — NO at the first real fill ≥ 60 s after publication;
    (3) the effective round trip in Tokyo, from opposite taker trades on one bucket within 60 s."""
    h = load_haneda(out)
    metars = load_metars(metar_path)
    mk = tokyo_markets(gamma_dir)
    print(f"Tokyo: {len(mk)} days, {sum(len(v) for v in mk.values())} buckets; feesEnabled then: "
          f"{sorted({str(b['fees']) for v in mk.values() for b in v})}")
    W = (("10–0 min before publication", -600, 0), ("first minute after", 0, 60), ("1–3 min after", 60, 180),
         ("3 min after → METAR receipt", 180, None))
    for m_ in (0.5, 0.0):
        agg = defaultdict(lambda: [0, 0.0, 0.0, 0.0, set()])
        nev = 0
        rule = []
        for day, bs in sorted(mk.items()):
            slots = sorted(ts for ts in h if jday(ts - 1) == day)
            for b in bs:
                lo, hi = b["range"]
                if hi is None:
                    continue
                run, trig = -99.0, None
                for ts in slots:
                    run = max(run, h[ts])
                    if run >= hi + 0.5 + m_:
                        trig = ts
                        break
                kill = next((m for m in metars if jday(m["obs"]) == day and m["t"] >= hi + 1), None)
                if trig is None or (trig // 60) % 30 == 0:
                    continue  # no reading, or a :00/:30 slot (the METAR itself)
                pub = trig + 6.8 * 60
                end = kill["rc"] if kill else pub + 6 * 3600
                if end <= pub:
                    continue
                nev += 1
                first = None
                for t in sorted(get_trades(b["cid"], trades_dir), key=lambda t: t["timestamp"]):
                    y, d = yes_side(t, b["yes"])
                    if d != -1 or y < 0.03:
                        continue
                    dt = t["timestamp"] - pub
                    if first is None and 60 <= dt < end - pub:
                        first = y
                    for name, a, z in W:
                        if a <= dt < (z if z is not None else end - pub):
                            g = agg[name]
                            g[0] += 1
                            g[1] += t["size"]
                            g[2] += t["size"] * (1 - y)
                            g[3] += t["size"] * ((0 if b["won"] else 1) - (1 - y))
                            g[4].add((day, b["label"]))
                if first is not None:
                    rule.append(dict(day=day, label=b["label"], won=0 if b["won"] else 1, y=first))
        print(f"\nm = {m_:.1f} °C: {nev} buckets with an in-between reading over the line before the METAR")
        print("  window                         fills  buckets  shares   NO paid $   result at settlement $")
        for name, _a, _z in W:
            g = agg[name]
            print(f"  {name:30} {g[0]:5}  {len(g[4]):7}  {g[1]:7.0f}  {g[2]:10.2f}  {g[3]:+10.2f}")
        if rule:
            pnl = [r["won"] - (1 - r["y"]) for r in rule]
            fee = [0.01 * (1 - r["y"]) * r["y"] for r in rule]  # weather taker fee per share, C·0.01·p·(1−p)
            mean, t = clustered(pnl, [r["day"] for r in rule])
            print(f"  rule at real prices (NO at the first real fill ≥ 60 s after publication, one per bucket): "
                  f"{len(rule)} buckets, NO won {sum(r['won'] for r in rule)}, {100 * mean:+.1f}¢/share (t {t:+.2f}), "
                  f"fee ~{100 * sum(fee) / len(fee):.2f}¢/share")
            for r in rule:
                print(f"     {r['day']} {r['label']:>8}  YES at fill {r['y']:.3f}  {'NO won' if r['won'] else 'NO LOST'}")
    # effective round trip from real fills
    sp = []
    for day, bs in mk.items():
        for b in bs:
            p = os.path.join(trades_dir, b["cid"][:18] + ".json")
            if not os.path.exists(p):
                continue
            tr = sorted((t["timestamp"], *yes_side(t, b["yes"])) for t in json.load(open(p)))
            tr = [x for x in tr if 0.10 <= x[1] <= 0.90 and 9 <= datetime.fromtimestamp(x[0], JST).hour < 17]
            for (t1, y1, d1), (t2, y2, d2) in zip(tr, tr[1:]):
                if d1 != d2 and t2 - t1 <= 60:
                    sp.append((y1 if d1 == 1 else y2) - (y2 if d1 == 1 else y1))
    sp.sort()
    if sp:
        q = lambda f: sp[int(f * (len(sp) - 1))]  # noqa: E731
        print(f"\nEffective round trip in Tokyo (taker buy − taker sell, same bucket, ≤ 60 s apart, YES 10–90¢, "
              f"09–17 JST): n {len(sp)}, median {100 * q(0.5):.1f}¢, p25 {100 * q(0.25):.1f}¢, p75 {100 * q(0.75):.1f}¢")


def peaks(out, recent_days=10):
    """When the day's report maximum is first reached (the :00/:30 readings rounded = the METAR),
    from OUT/haneda.csv plus JMA's last `recent_days` days through `58_`; in JST and Israel winter
    time (UTC+2, i.e. JST − 7 h)."""
    from importlib import import_module
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    w = import_module("58_tokyo_watch")
    days = defaultdict(dict)
    for ts, v in load_haneda(out).items():
        t = datetime.fromtimestamp(ts, JST)
        days[t.date()][t] = v
    today = datetime.now(JST).date()
    for k in range(1, recent_days + 1):
        d = today - timedelta(days=k)
        if d not in days:
            days[d] = w.readings(d)
    hrs, midnight = [], 0
    for d, rs in sorted(days.items()):
        if len(rs) < 140:
            continue
        rep = {t: math.floor(v + 0.5) for t, v in rs.items() if t.minute in (0, 30)}
        first = min(t for t, v in rep.items() if v == max(rep.values()))
        if first.hour == 0 and first.minute == 0:
            midnight += 1
        else:
            hrs.append(first.hour + first.minute / 60)
    hrs.sort()

    def f(h, shift=0):
        h = (h - shift) % 24
        return f"{int(h):02d}:{int(round(h % 1 * 60)):02d}"
    q = [hrs[int(p * (len(hrs) - 1))] for p in (0.1, 0.25, 0.5, 0.75, 0.9)]
    print(f"{len(hrs) + midnight} days; the report max came at 00:00 (the day only cooled) on {midnight}")
    print("other days, first time the report max is reached — p10 / p25 / median / p75 / p90:")
    print("  JST:    " + " / ".join(f(h) for h in q))
    print("  Israel: " + " / ".join(f(h, 7) for h in q) + "  (winter, UTC+2)")


def clustered(pnl, keys):
    n = len(pnl)
    m = sum(pnl) / n
    g = defaultdict(float)
    for p, k in zip(pnl, keys):
        g[k] += p - m
    G = len(g)
    if G < 2:
        return m, float("nan")
    se = math.sqrt(G / (G - 1) * sum(v * v for v in g.values())) / n
    return m, (m / se if se > 0 else float("nan"))


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "fetch":
        fetch(sys.argv[2], sys.argv[3], sys.argv[4])
    elif mode == "stage1":
        stage1(sys.argv[2], sys.argv[3])
    elif mode == "stage2":
        stage2(sys.argv[2], sys.argv[3], sys.argv[4])
    elif mode == "timing":
        timing(sys.argv[2], sys.argv[3], sys.argv[4])
    elif mode == "above":
        above(sys.argv[2], sys.argv[3], sys.argv[4])
    elif mode == "fills":
        fills(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
    elif mode == "peaks":
        peaks(sys.argv[2])
