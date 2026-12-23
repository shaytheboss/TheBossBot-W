"""R-2026-12-23d. Usage: python -I 61_who_leads_the_report.py [fast|waiting]

Who is faster than the report? For each city, buckets killed by a routine METAR (24.11-22.12):
when did YES first trade below 5c (after >= 15c within the previous 30 min), relative to the
killing METAR's observation time? Trades: data-api v2 taker tape. METARs: IEM. Before the report
= someone trades on a faster source of the same sensor."""
import httpx, json, re, csv, asyncio, collections, sys
from datetime import datetime, timedelta, timezone, date
from zoneinfo import ZoneInfo
FAST = {"amsterdam": ("EHAM", "Europe/Amsterdam"), "paris": ("LFPB", "Europe/Paris"), "seoul": ("RKSI", "Asia/Seoul"),
          "busan": ("RKPK", "Asia/Seoul"), "tokyo": ("RJTT", "Asia/Tokyo"), "helsinki": ("EFHK", "Europe/Helsinki")}
WAITING = {"madrid": ("LEMD", "Europe/Madrid"), "munich": ("EDDM", "Europe/Berlin"), "london": ("EGLC", "Europe/London"),
          "milan": ("LIMC", "Europe/Rome"), "istanbul": ("LTFM", "Europe/Istanbul"), "ankara": ("LTAC", "Europe/Istanbul"),
          "tel-aviv": ("LLBG", "Asia/Jerusalem"), "warsaw": ("EPWA", "Europe/Warsaw"), "moscow": ("UUWW", "Europe/Moscow")}
CITIES = FAST if len(sys.argv) > 1 and sys.argv[1] == 'fast' else WAITING
async def main():
    async with httpx.AsyncClient(timeout=90) as c:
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
        for city, (icao, tzn) in CITIES.items():
            tz = ZoneInfo(tzn)
            r = await c.get("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py", params=dict(station=icao, data="metar",
                year1=2026, month1=11, day1=23, year2=2026, month2=12, day2=24, tz="Etc/UTC", format="onlycomma", report_type=[3, 4]))
            met = []
            for row in csv.DictReader(r.text.splitlines()):
                raw = row["metar"]
                if raw.startswith("SPECI"): continue
                m = re.search(r" (M?\d{2})/(M?\d{2}|//) ", raw)
                if m: met.append((datetime.strptime(row["valid"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc), int(m.group(1).replace("M", "-"))))
            met.sort()
            mins = collections.Counter(t.minute for t, _ in met).most_common(2)
            B = []
            for k in range(29):
                d = date(2026, 11, 24) + timedelta(days=k)
                j = (await c.get("https://gamma-api.polymarket.com/events", params={"slug": f"highest-temperature-in-{city}-on-{d:%B}-{d.day}-{d.year}".lower()})).json()
                if not j: continue
                for mk in j[0]["markets"]:
                    lab = mk.get("groupItemTitle") or ""
                    if "°F" in lab or "higher" in lab: continue
                    try:
                        n = int(re.search(r"-?\d+", lab).group()); pr = [float(x) for x in json.loads(mk["outcomePrices"])]
                        yi = [o.lower() for o in json.loads(mk["outcomes"])].index("yes")
                    except Exception: continue
                    if pr[yi] > 0.01 or not mk.get("closed"): continue
                    t0 = datetime(d.year, d.month, d.day, tzinfo=tz).astimezone(timezone.utc); t1 = t0 + timedelta(days=1)
                    kill = next((t for t, v in met if t0 <= t < t1 and v > n), None)      # first routine METAR above the top
                    if kill: B.append(dict(day=d, hi=n, cid=mk["conditionId"], kill=kill, yi=yi))
            tapes = await asyncio.gather(*[tape(b["cid"]) for b in B])
            lags = []
            for b, tp in zip(B, tapes):
                pts = []
                for x in tp:
                    o = (x.get("outcome") or "").lower()
                    y = x["price"] if o == "yes" else 1 - x["price"]
                    pts.append((x["timestamp"], y))
                pts.sort()
                kill = b["kill"].timestamp()
                for i, (ts, y) in enumerate(pts):
                    if ts < kill - 3 * 3600 or ts > kill + 3600: continue
                    if y < 0.05 and any(q >= 0.15 for tt, q in pts[max(0, i - 200):i] if ts - tt <= 1800):
                        lags.append((ts - kill) / 60); break
            lags.sort()
            n = len(lags)
            if not n: print(f"{city:10s} {icao} no collapses"); continue
            pre = sum(1 for l in lags if l < 0); pre5 = sum(1 for l in lags if l < -5)
            q = lambda f: lags[min(n - 1, int(f * n))]
            print(f"{city:10s} {icao} METAR at :{mins[0][0]:02d}/:{mins[1][0]:02d} | killed buckets {len(B)}, collapses {n} | "
                  f"BEFORE the report's obs time: {pre} ({100*pre/n:.0f}%), >5 min before: {pre5} ({100*pre5/n:.0f}%) | "
                  f"lag median {q(.5):+.1f} min, p25 {q(.25):+.1f}, p75 {q(.75):+.1f}")
asyncio.run(main())
