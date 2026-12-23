"""R-2026-12-23b: Helsinki — FMI's 10-minute reading at Helsinki-Vantaa (fmisid 100968) against EFHK.

Three parts, each a separate step (as run on 23.12; standard httpx, public endpoints, no key):
    python -I 60_helsinki_fmi.py poll <minutes>   # when each new 10-minute slot first appears (every 15 s)
    python -I 60_helsinki_fmi.py stage1           # FMI vs EFHK routine METARs, 23.11-23.12 (IEM) -> fmi.csv, metar.csv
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

if __name__ == "__main__":
    {"poll": _poll, "stage1": _stage1, "stage3": _stage3}[sys.argv[1]]()
