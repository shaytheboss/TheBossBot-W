"""R-2026-12-23b: Helsinki — FMI's 10-minute reading at Helsinki-Vantaa (fmisid 100968) against EFHK.

Three parts, each a separate step (as run on 23.12; standard httpx, public endpoints, no key):
    python -I 60_helsinki_fmi.py poll <minutes>   # when each new 10-minute slot first appears (every 15 s)
    python -I 60_helsinki_fmi.py stage1           # FMI vs EFHK routine METARs, 23.11-23.12 (IEM) -> fmi.csv, metar.csv
    python -I 60_helsinki_fmi.py stage2           # R-2026-12-23c: NO after an in-between reading, first real fill
    python -I 60_helsinki_fmi.py stage3           # minute of the 10-minute cycle at which dead buckets' YES collapsed
Run in an empty working folder; stage3 reads stage1's CSVs.
"""
import sys

# ---------------- step: poll ----------------
def _poll():
    """Poll FMI 10-minute t2m at Helsinki-Vantaa every 15 s; log when each new slot first appears."""
    import httpx, time, re, sys
    from datetime import datetime, timezone, timedelta
    U = "https://opendata.fmi.fi/wfs"
    seen = set(); end = time.time() + float(sys.argv[2]) * 60
    c = httpx.Client(timeout=30)
    while time.time() < end:
        st = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:00Z")
        try:
            r = c.get(U, params=dict(service="WFS", version="2.0.0", request="getFeature", storedquery_id="fmi::observations::weather::simple",
                                     fmisid="100968", parameters="t2m", timestep="10", starttime=st), headers={"Cache-Control": "no-cache"})
            now = datetime.now(timezone.utc)
            for t, v in re.findall(r"<BsWfs:Time>([^<]+)</BsWfs:Time>.*?<BsWfs:ParameterValue>([^<]+)<", r.text, re.S):
                if t not in seen and v != "NaN":
                    seen.add(t)
                    if len(seen) > 1 or True:
                        ts = datetime.fromisoformat(t.replace("Z", "+00:00"))
                        print(f"{now:%H:%M:%S} slot {t[11:16]} {v:>5}  +{(now - ts).total_seconds()/60:.2f} min  age header={r.headers.get('age')} cache={r.headers.get('cache-control')}", flush=True)
        except Exception as e:
            print("err", e, flush=True)
        time.sleep(15)

# ---------------- step: stage1 ----------------
def _stage1():
    """Stage 1, Helsinki: does FMI's 10-minute t2m at Helsinki-Vantaa (fmisid 100968), rounded half up,
    equal EFHK's routine METAR temperature at the same minute? FMI from opendata.fmi.fi (weekly chunks),
    METARs from IEM. Writes fmi.csv, metar.csv."""
    import httpx, re, csv, math, collections
    from datetime import datetime, timedelta, timezone
    c = httpx.Client(timeout=120)
    start = datetime(2026, 11, 23, tzinfo=timezone.utc); end = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    fmi = {}
    t = start
    while t < end:
        t2 = min(t + timedelta(days=6), end)
        r = c.get("https://opendata.fmi.fi/wfs", params=dict(service="WFS", version="2.0.0", request="getFeature",
            storedquery_id="fmi::observations::weather::simple", fmisid="100968", parameters="t2m", timestep="10",
            starttime=t.strftime("%Y-%m-%dT%H:%M:%SZ"), endtime=t2.strftime("%Y-%m-%dT%H:%M:%SZ")))
        for ts, v in re.findall(r"<BsWfs:Time>([^<]+)</BsWfs:Time>.*?<BsWfs:ParameterValue>([^<]+)<", r.text, re.S):
            if v != "NaN": fmi[datetime.fromisoformat(ts.replace("Z", "+00:00"))] = float(v)
        t = t2
    r = c.get("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py", params=dict(station="EFHK", data="metar",
        year1=2026, month1=11, day1=23, year2=2026, month2=12, day2=24, tz="Etc/UTC", format="onlycomma", report_type=[3, 4]))
    met = []
    for row in csv.DictReader(r.text.splitlines()):
        raw = row["metar"]
        if raw.startswith("SPECI") or " SPECI " in raw[:20]: continue
        m = re.search(r" (M?\d{2})/(M?\d{2}|//) ", raw)
        if not m: continue
        temp = int(m.group(1).replace("M", "-"))
        ts = datetime.strptime(row["valid"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
        met.append((ts, temp, raw))
    print("FMI readings", len(fmi), "METARs", len(met))
    def rnd(x): return math.floor(x + 0.5)
    def rnd_away(x): return int(math.copysign(math.floor(abs(x) + 0.5), x))   # ICAO: -0.5 -> -1 ("M01")? test both
    match = collections.Counter(); diffs = collections.Counter(); minutes = collections.Counter()
    for ts, temp, raw in met:
        minutes[ts.minute] += 1
        v = fmi.get(ts)
        if v is None: match["no fmi"] += 1; continue
        match["n"] += 1; match["eq_halfup"] += rnd(v) == temp; match["eq_away"] += rnd_away(v) == temp
        diffs[temp - rnd_away(v)] += 1
    print("METAR minutes", minutes.most_common(5))
    print("compared", match["n"], "| equal (half up)", match["eq_halfup"], f"{100*match['eq_halfup']/match['n']:.1f}%",
          "| equal (half away from zero)", match["eq_away"], f"{100*match['eq_away']/match['n']:.1f}%", "| missing", match["no fmi"])
    print("METAR - round(FMI):", sorted(diffs.items()))
    with open("fmi.csv", "w") as f: f.writelines(f"{k.isoformat()},{v}\n" for k, v in sorted(fmi.items()))
    with open("metar.csv", "w") as f: f.writelines(f"{a.isoformat()},{b}\n" for a, b, _ in met)

# ---------------- step: stage3 ----------------
def _stage3():
    """Stage 3, Helsinki: when does the price of a bucket that died collapse, relative to FMI's 10-minute
    readings (published ~+2.6 min) and EFHK's METARs (:20/:50)? Minute prices: data-api v2 prices-history.
    Collapse = first minute YES < 5c after being >= 20c within the previous 30 min, on buckets that lost."""
    import httpx, json, math, collections, asyncio
    from datetime import datetime, timedelta, timezone, date
    from zoneinfo import ZoneInfo
    H = ZoneInfo("Europe/Helsinki")
    fmi = {datetime.fromisoformat(a): float(b) for a, b in (l.strip().split(",") for l in open("fmi.csv"))}
    met = {datetime.fromisoformat(a): int(b) for a, b in (l.strip().split(",") for l in open("metar.csv"))}
    rnd = lambda x: math.floor(x + 0.5)
    async def main():
        async with httpx.AsyncClient(timeout=60) as c:
            evs = []
            for d in [date(2026, 11, 24) + timedelta(days=k) for k in range(29)]:
                slug = f"highest-temperature-in-helsinki-on-{d:%B}-{d.day}-{d.year}".lower()
                j = (await c.get("https://gamma-api.polymarket.com/events", params={"slug": slug})).json()
                if j: evs.append((d, j[0]))
            out = []
            sem = asyncio.Semaphore(8)
            async def ph(tok, t0, t1):
                async with sem:
                    r = await c.get("https://data-api.polymarket.com/v2/prices-history", params=dict(token_id=tok, start=int(t0), end=int(t1), bucket_seconds=60, limit=5000))
                return [(x["timestamp"], x["price"]) for x in r.json().get("data", []) if x.get("resolution_seconds") != 0]
            jobs = []
            for d, e in evs:
                t0 = (datetime(d.year, d.month, d.day, 0, tzinfo=H) - timedelta(hours=1)).timestamp(); t1 = datetime(d.year, d.month, d.day, 23, 59, tzinfo=H).timestamp()
                for m in e["markets"]:
                    try:
                        toks = json.loads(m["clobTokenIds"]); pr = [float(x) for x in json.loads(m["outcomePrices"])]; outc = [o.lower() for o in json.loads(m["outcomes"])]
                    except Exception: continue
                    yi = outc.index("yes")
                    if not m.get("closed") or pr[yi] > 0.01: continue           # buckets that lost only
                    jobs.append((d, m.get("groupItemTitle"), toks[yi], t0, t1))
            series = await asyncio.gather(*[ph(j[2], j[3], j[4]) for j in jobs])
            print("events", len(evs), "losing buckets", len(jobs), "median points per series", sorted(len(s) for s in series)[len(series)//2])
            rows = []
            for (d, lab, tok, t0, t1), s in zip(jobs, series):
                s.sort()
                for i, (ts, p) in enumerate(s):
                    if p < 0.05 and any(q >= 0.15 for tt, q in s[max(0, i - 30):i] if ts - tt <= 1800):
                        t = datetime.fromtimestamp(ts, timezone.utc)
                        slot = t.replace(minute=t.minute // 10 * 10, second=0)
                        # the newest FMI slot published by then (+3 min) and the newest METAR received (+4 min)
                        rows.append(dict(day=d, lab=lab, t=t, mic=t.minute % 10, slotmin=slot.minute)); break
            cyc = collections.Counter(r["mic"] for r in rows)
            print("collapses", len(rows), "on", len({r["day"] for r in rows}), "days")
            print("minute of the 10-min cycle:", [cyc[k] for k in range(10)])
            rep = [r for r in rows if r["slotmin"] in (20, 50)]; btw = [r for r in rows if r["slotmin"] not in (20, 50)]
            print("in a METAR cycle (:20-:29, :50-:59):", len(rep), [collections.Counter(r["mic"] for r in rep)[k] for k in range(10)])
            print("between reports (:00 :10 :30 :40 cycles):", len(btw), [collections.Counter(r["mic"] for r in btw)[k] for k in range(10)])
            for r in sorted(rows, key=lambda r: r["t"])[:60]:
                print(f"  {r['day']} {r['lab']:>14} {r['t'].astimezone(H):%H:%M}")
    asyncio.run(main())

# ---------------- step: stage2 (R-2026-12-23c, pre-registered) ----------------
def _stage2():
    """Stage 2, Helsinki (R-2026-12-23c, pre-registered): NO on a bucket an FMI between-report reading
    has killed, at the first real taker fill >= 60 s after publication. Reads fmi.csv / metar.csv (stage1)."""
    import httpx, json, math, re, collections, asyncio
    from datetime import datetime, timedelta, timezone, date
    from zoneinfo import ZoneInfo
    H = ZoneInfo("Europe/Helsinki")
    fmi = sorted((datetime.fromisoformat(a), float(b)) for a, b in (l.strip().split(",") for l in open("fmi.csv")))
    met = sorted((datetime.fromisoformat(a), int(b)) for a, b in (l.strip().split(",") for l in open("metar.csv")))
    def cl_t(vals, groups):
        n = len(vals)
        if n < 3: return (sum(vals) / n if n else None), None
        m = sum(vals) / n; ag = collections.defaultdict(lambda: [0.0, 0])
        for v, g in zip(vals, groups): ag[g][0] += v; ag[g][1] += 1
        G = len(ag)
        if G < 3: return m, None
        se = math.sqrt(G / (G - 1) * sum((s - c * m) ** 2 for s, c in ag.values())) / n
        return m, (m / se if se else None)
    async def main():
        async with httpx.AsyncClient(timeout=60) as c:
            sem = asyncio.Semaphore(8)
            async def tape(cid):
                rows, cur = [], None
                async with sem:
                    for _ in range(30):
                        p = {"condition": cid, "limit": 1000}
                        if cur: p["cursor"] = cur
                        j = (await c.get("https://data-api.polymarket.com/v2/trades", params=p)).json()
                        rows += j.get("data", []); cur = (j.get("pagination") or {}).get("next_cursor")
                        if not (j.get("pagination") or {}).get("has_more"): break
                return rows
            B = []
            for k in range(29):
                d = date(2026, 11, 24) + timedelta(days=k)
                j = (await c.get("https://gamma-api.polymarket.com/events", params={"slug": f"highest-temperature-in-helsinki-on-{d:%B}-{d.day}-{d.year}".lower()})).json()
                if not j: continue
                for m in j[0]["markets"]:
                    lab = m.get("groupItemTitle") or ""
                    try:
                        n = int(re.search(r"-?\d+", lab).group()); pr = [float(x) for x in json.loads(m["outcomePrices"])]
                        yi = [o.lower() for o in json.loads(m["outcomes"])].index("yes")
                    except Exception: continue
                    if "higher" in lab or not m.get("closed") or not (max(pr) >= 0.99): continue
                    B.append(dict(day=d, lab=lab, hi=n, lost=pr[yi] <= 0.01, cid=m["conditionId"]))
            tapes = await asyncio.gather(*[tape(b["cid"]) for b in B])
        print("buckets with a top:", len(B), "| trades fetched:", sum(len(t) for t in tapes))
        for mg in (0.1, 0.0, 0.5):
            for pub_off in (3.3, 5.0):
                res, grp, ent = [], [], []
                for b, tp in zip(B, tapes):
                    t0 = datetime(b["day"].year, b["day"].month, b["day"].day, tzinfo=H).astimezone(timezone.utc); t1 = t0 + timedelta(days=1)
                    rs = [(t, v) for t, v in fmi if t0 <= t < t1]; ms = [(t + timedelta(minutes=1.5), v) for t, v in met if t0 <= t < t1]
                    rm, trig = None, None
                    for t, v in rs:
                        rm = v if rm is None else max(rm, v)
                        if t.minute in (0, 10, 30, 40) and rm >= b["hi"] + 0.5 + mg - 1e-9:
                            pub = t + timedelta(minutes=pub_off)
                            if any(v2 > b["hi"] for t2, v2 in ms if t2 <= pub): break          # a report already killed it
                            trig = (t, pub); break
                    if not trig: continue
                    cand = []
                    for x in tp:
                        ts = datetime.fromtimestamp(x["timestamp"], timezone.utc)
                        if ts < trig[1] + timedelta(seconds=60): continue
                        o = (x.get("outcome") or "").lower()
                        if x["side"] == "BUY" and o == "no": nop = x["price"]
                        elif x["side"] == "SELL" and o == "yes": nop = 1 - x["price"]
                        else: continue
                        if nop > 0.97: continue
                        cand.append((ts, nop))
                    if not cand: continue
                    ts, nop = min(cand)
                    r = (1.0 if b["lost"] else 0.0) - nop
                    res.append(100 * r); grp.append(b["day"]); ent.append((b, trig[0], ts, nop, r))
                m_, t_ = cl_t(res, grp)
                won = sum(1 for e in ent if e[0]["lost"])
                print(f"m={mg:.1f} pub=+{pub_off} min: entries {len(res)} on {len(set(grp))} days, NO won {won}/{len(res)}, "
                      f"mean {m_ if m_ is None else round(m_, 2)}c/share, t {None if t_ is None else round(t_, 2)}")
                if mg == 0.1 and pub_off == 3.3:
                    for b, tr, ts, nop, r in ent:
                        print(f"   {b['day']} {b['lab']:>12} reading {tr.astimezone(H):%H:%M}  fill {ts.astimezone(H):%H:%M:%S}  NO {nop:.3f}  {'won' if b['lost'] else 'LOST'} {100*r:+.1f}c")
    asyncio.run(main())

if __name__ == "__main__":
    {"poll": _poll, "stage1": _stage1, "stage2": _stage2, "stage3": _stage3}[sys.argv[1]]()
