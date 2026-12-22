"""The Researcher's data step: who makes money in Polymarket's daily
highest-temperature markets, and how. Public data only; nothing is traded.

Usage:
    python -I 20_researcher_wallets.py <reports_dir> [days=14] [wallets=20]

Writes <reports_dir>/<YYYY-MM-DD>-wallets.md (the report) and
<reports_dir>/latest.json (the numbers, read by the next run to say what
changed). Prints a short summary. ~1,000-2,000 public HTTP requests, a few
minutes; no API key.

Method (see docs/RESEARCH.md, R-2026-11-27g, for why):
  1. Weather leaderboard (data-api v2), week / month / all-time, top 300 each.
  2. The top wallets by this month's P&L that are positive this month.
  3. Their trades over the last <days> days; temperature markets only.
  4. How each traded market settled (Gamma, closed events).
  5. Per wallet: P&L and return on settled markets, first vs second half of the
     window, YES/NO, prices, sells, days before the event (city calendar),
     local hour, UTC burst start times and how bot-like the buying is.
  5b. Every fill is tagged taker or maker (two pulls: taker_only=false and
     true); P&L is split by role. Before 2026-12-22 only taker fills were seen.
  6. Copy test for the top wallets (their taker buys): what buying the same token 1 h and 3 h
     after them would have made (data-api v2 5-minute price, minus a 2c half-spread),
     clustered by market.
  7. What changed since the last run (latest.json).
"""
import asyncio, json, math, os, sys, time, urllib.parse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import httpx

TZ = {'amsterdam':'Europe/Amsterdam','ankara':'Europe/Istanbul','atlanta':'America/New_York','austin':'America/Chicago',
 'beijing':'Asia/Shanghai','buenos-aires':'America/Argentina/Buenos_Aires','busan':'Asia/Seoul','cape-town':'Africa/Johannesburg',
 'chengdu':'Asia/Shanghai','chicago':'America/Chicago','chongqing':'Asia/Shanghai','dallas':'America/Chicago','denver':'America/Denver',
 'guangzhou':'Asia/Shanghai','helsinki':'Europe/Helsinki','hong-kong':'Asia/Hong_Kong','houston':'America/Chicago','istanbul':'Europe/Istanbul',
 'jeddah':'Asia/Riyadh','karachi':'Asia/Karachi','kuala-lumpur':'Asia/Kuala_Lumpur','london':'Europe/London','los-angeles':'America/Los_Angeles',
 'lucknow':'Asia/Kolkata','madrid':'Europe/Madrid','manila':'Asia/Manila','mexico-city':'America/Mexico_City','miami':'America/New_York',
 'milan':'Europe/Rome','moscow':'Europe/Moscow','munich':'Europe/Berlin','nyc':'America/New_York','panama-city':'America/Panama','paris':'Europe/Paris',
 'qingdao':'Asia/Shanghai','san-francisco':'America/Los_Angeles','sao-paulo':'America/Sao_Paulo','seattle':'America/Los_Angeles','seoul':'Asia/Seoul',
 'shanghai':'Asia/Shanghai','shenzhen':'Asia/Shanghai','singapore':'Asia/Singapore','taipei':'Asia/Taipei','tel-aviv':'Asia/Jerusalem',
 'tokyo':'Asia/Tokyo','toronto':'America/Toronto','warsaw':'Europe/Warsaw','wellington':'Pacific/Auckland','wuhan':'Asia/Shanghai'}

DATA = "https://data-api.polymarket.com/v2"
GAMMA = "https://gamma-api.polymarket.com"
HALF_SPREAD = 0.02
COPY_WALLETS = 4
COPY_SAMPLE = 200          # buys per wallet, spread evenly over the window

OUT = sys.argv[1]
DAYS = int(sys.argv[2]) if len(sys.argv) > 2 else 14
NWALLETS = int(sys.argv[3]) if len(sys.argv) > 3 else 20
NOW = datetime.now(timezone.utc)
SINCE = int((NOW - timedelta(days=DAYS)).timestamp())
TODAY = NOW.date()


async def get(client, url, params=None, tries=6):
    for k in range(tries):
        try:
            r = await client.get(url, params=params)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 500, 502, 503, 504):
                await asyncio.sleep(2 ** k)
                continue
            return None
        except Exception:
            await asyncio.sleep(2 ** k)
    return None


def city_of(slug):
    return slug.split("highest-temperature-in-")[1].split("-on-")[0]


def day_of(slug):
    try:
        return datetime.strptime(slug.rsplit("-on-", 1)[1], "%B-%d-%Y").date()
    except Exception:
        return None


async def leaderboard(client, period):
    rows, cur = [], None
    for _ in range(3):
        p = {"category": "weather", "time_period": period, "limit": 100}
        if cur:
            p["cursor"] = cur
        j = await get(client, f"{DATA}/leaderboard", p)
        if not j:
            break
        rows += j.get("data", [])
        cur = (j.get("pagination") or {}).get("next_cursor")
        if not (j.get("pagination") or {}).get("has_more"):
            break
    return rows


async def trades_of(client, wallet, taker_only=False):
    """The wallet's fills since SINCE. data-api v2 /trades returns TAKER fills
    only unless taker_only=false is sent (found in R-2026-12-22a); maker fills
    were missing from every report before 2026-12-22."""
    out, cur = [], None
    for _ in range(100):
        p = {"user": wallet, "limit": 1000, "taker_only": "true" if taker_only else "false"}
        if cur:
            p["cursor"] = cur
        j = await get(client, f"{DATA}/trades", p)
        if not j or not j.get("data"):
            break
        out += j["data"]
        cur = (j.get("pagination") or {}).get("next_cursor")
        if min(t["timestamp"] for t in j["data"]) < SINCE or not (j.get("pagination") or {}).get("has_more"):
            break
    return [t for t in out if t["timestamp"] >= SINCE]


async def settled_event(client, slug):
    """{token: won} for a closed, decided event, else {}."""
    for extra in ({"closed": "true"}, {}):
        j = await get(client, f"{GAMMA}/events", {"slug": slug, "limit": 1, **extra})
        if j:
            e = j[0] if isinstance(j, list) else j
            res = {}
            for m in e.get("markets", []):
                try:
                    toks = json.loads(m["clobTokenIds"]); prices = [float(x) for x in json.loads(m["outcomePrices"])]
                except Exception:
                    continue
                if not (m.get("closed") and sorted(prices)[0] <= 0.01 and sorted(prices)[-1] >= 0.99):
                    continue
                for t, p in zip(toks, prices):
                    res[t] = p >= 0.99
            if res:
                return res
    return {}


PRICE_FAILS = Counter()     # price-history lookups that returned nothing usable


async def mid_after(client, token, ts):
    """Price ~1 h and ~3 h after ts, 5-minute buckets.

    data-api v2 /prices-history (CLOB /prices-history was retired in Dec 2026
    and answers 410). Points are oldest first; a resolution_seconds == 0 point
    at exactly 0 or 1 is the on-chain settlement payout, not a tradable price,
    so it is dropped."""
    j = await get(client, f"{DATA}/prices-history",
                  {"token_id": token, "start": ts, "end": ts + 3 * 3600 + 900, "bucket_seconds": 300})
    if j is None:
        PRICE_FAILS["error"] += 1
    h = [{"t": x["timestamp"], "p": x["price"]} for x in ((j or {}).get("data") or [])
         if not (x.get("resolution_seconds") == 0 and x.get("price") in (0, 1))]
    if j is not None and not h:
        PRICE_FAILS["empty"] += 1
    def at(t):
        best = [x for x in h if x["t"] <= t]
        return best[-1]["p"] if best and t - best[-1]["t"] <= 1800 else None
    return at(ts + 3600), at(ts + 3 * 3600)


def cluster_t(values, groups):
    n = len(values)
    if n < 10:
        return None, None
    m = sum(values) / n
    agg = defaultdict(lambda: [0.0, 0])
    for v, g in zip(values, groups):
        agg[g][0] += v; agg[g][1] += 1
    G = len(agg)
    if G < 5:
        return m, None
    se = math.sqrt(G / (G - 1) * sum((s - c * m) ** 2 for s, c in agg.values())) / n
    return m, (m / se if se > 0 else None)


async def main():
    os.makedirs(OUT, exist_ok=True)
    sem = asyncio.Semaphore(6)
    async with httpx.AsyncClient(headers={"User-Agent": "Mozilla/5.0"}, timeout=40) as client:
        async def lim(coro):
            async with sem:
                return await coro
        lb = {p: await leaderboard(client, p) for p in ("week", "month", "all")}
        allt = {r["user_id"]: r for r in lb["all"]}; wk = {r["user_id"]: r for r in lb["week"]}
        month = sorted([r for r in lb["month"] if r["pnl"] > 0], key=lambda r: -r["pnl"])[:NWALLETS]
        wallets = {r["user_id"]: dict(name=r["user_name"], month_pnl=r["pnl"], month_vol=r["volume"],
                                      all_pnl=(allt.get(r["user_id"]) or {}).get("pnl"),
                                      week_pnl=(wk.get(r["user_id"]) or {}).get("pnl")) for r in month}
        tr = await asyncio.gather(*(lim(trades_of(client, w)) for w in wallets))
        tk = await asyncio.gather(*(lim(trades_of(client, w, taker_only=True)) for w in wallets))
        trades = dict(zip(wallets, tr))
        for w, taker in zip(wallets, tk):                         # role of each fill: T = taker, M = maker
            keys = {(t["transaction_hash"], t["token_id"], t["side"]) for t in taker}
            for t in trades[w]:
                t["role"] = "T" if (t["transaction_hash"], t["token_id"], t["side"]) in keys else "M"
        for w, ts in trades.items():
            wallets[w]["trades_all"] = len(ts)
            trades[w] = [t for t in ts if "highest-temperature" in (t.get("event_slug") or "")]
            wallets[w]["trades_temp"] = len(trades[w])
        slugs = sorted({t["event_slug"] for ts in trades.values() for t in ts if (day_of(t["event_slug"]) or TODAY) < TODAY})
        res = await asyncio.gather(*(lim(settled_event(client, s)) for s in slugs))
        won = {}
        for r in res:
            won.update(r)

        report = {}
        for w, ts in trades.items():
            info = wallets[w]
            rows = []
            for t in ts:
                if t["token_id"] not in won:
                    continue
                d = day_of(t["event_slug"]); c = city_of(t["event_slug"])
                tz = ZoneInfo(TZ.get(c, "UTC")); loc = datetime.fromtimestamp(t["timestamp"], tz)
                rows.append(dict(t=t, won=won[t["token_id"]], day=d, lead=(d - loc.date()).days if d else None,
                                 lh=loc.hour, buy=t["side"] == "BUY", yes=(t.get("outcome") or "").lower() == "yes",
                                 usd=t["size"] * t["price"], cash=(-1 if t["side"] == "BUY" else 1) * t["size"] * t["price"],
                                 pay=(1 if t["side"] == "BUY" else -1) * t["size"] * (1.0 if won[t["token_id"]] else 0.0)))
            buys = [r for r in rows if r["buy"]]
            bought = sum(r["usd"] for r in buys)
            pnl = sum(r["cash"] + r["pay"] for r in rows)
            mid_day = TODAY - timedelta(days=DAYS // 2)
            h1 = sum(r["cash"] + r["pay"] for r in rows if r["day"] and r["day"] < mid_day)
            h2 = pnl - h1
            pnl_t = sum(r["cash"] + r["pay"] for r in rows if r["t"]["role"] == "T")
            pnl_m = pnl - pnl_t
            maker_share = (sum(r["usd"] for r in buys if r["t"]["role"] == "M") / bought) if bought else None
            tbuys = [r for r in buys if r["t"]["role"] == "T"]            # bursts and timing: the wallet's own initiative
            bts = sorted(r["t"]["timestamp"] for r in tbuys)
            bursts, cur = [], bts[:1]
            for a, b in zip(bts, bts[1:]):
                if b - a > 600:
                    bursts.append(cur); cur = [b]
                else:
                    cur.append(b)
            if cur:
                bursts.append(cur)
            big = [b for b in bursts if len(b) >= 10]
            slots = Counter(datetime.fromtimestamp(b[0], timezone.utc).strftime("%H:") + f"{datetime.fromtimestamp(b[0], timezone.utc).minute // 10 * 10:02d}" for b in big)
            leads = Counter(r["lead"] for r in buys)
            bands = []
            for lo, hi in ((0, .1), (.1, .25), (.25, .4), (.4, .6), (.6, .8), (.8, .95), (.95, 1.01)):
                x = [r for r in buys if lo <= r["t"]["price"] < hi]
                if x:
                    bands.append(dict(band=f"{int(lo*100)}-{int(min(hi,1)*100)}c", buys=len(x),
                                      won=round(sum(r["won"] for r in x) / len(x), 3),
                                      paid=round(sum(r["t"]["price"] for r in x) / len(x), 3),
                                      pnl=round(sum(r["t"]["size"] * ((1 if r["won"] else 0) - r["t"]["price"]) for r in x), 1)))
            usd_lead = defaultdict(float)
            for r in buys:
                usd_lead[r["lead"]] += r["usd"]
            style = []
            if tbuys and sum(len(b) for b in big) / len(tbuys) >= 0.25: style.append("bot-like bursts")
            if maker_share is not None and maker_share >= 0.5: style.append("mostly maker")
            if bought and usd_lead.get(0, 0) / bought >= 0.6: style.append("event day")
            if bought and sum(v for k, v in usd_lead.items() if k is not None and k >= 1) / bought >= 0.6: style.append("day(s) before")
            yes_share = (sum(r["usd"] for r in buys if r["yes"]) / bought) if bought else None
            avg_price = (sum(r["t"]["price"] for r in buys) / len(buys)) if buys else None
            if yes_share is not None and yes_share <= 0.2 and avg_price and avg_price >= 0.85: style.append("NO on near-certain buckets")
            if yes_share is not None and yes_share >= 0.6 and avg_price and avg_price < 0.45: style.append("YES at low prices")
            sells = sum(1 for r in rows if not r["buy"])
            report[w] = dict(name=info["name"], month_pnl=round(info["month_pnl"]), all_pnl=None if info["all_pnl"] is None else round(info["all_pnl"]),
                             trades_temp=info["trades_temp"], trades_other=info["trades_all"] - info["trades_temp"],
                             settled_buys=len(buys), bought=round(bought), pnl=round(pnl), ret=round(100 * pnl / bought, 1) if bought else None,
                             pnl_h1=round(h1), pnl_h2=round(h2), yes_share=None if yes_share is None else round(100 * yes_share),
                             avg_price=None if avg_price is None else round(100 * avg_price, 1), sell_pct=round(100 * sells / len(rows)) if rows else None,
                             leads={str(k): round(v) for k, v in sorted(usd_lead.items(), key=lambda kv: (kv[0] is None, kv[0] or 0))},
                             local_hours=[h for h, _ in Counter(r["lh"] for r in buys).most_common(4)],
                             burst_share=round(100 * sum(len(b) for b in big) / len(tbuys)) if tbuys else None,
                             pnl_taker=round(pnl_t), pnl_maker=round(pnl_m),
                             maker_share=None if maker_share is None else round(100 * maker_share),
                             burst_slots_utc=[s for s, _ in slots.most_common(5)], bands=bands, style=style)

        top = sorted((w for w in report if report[w]["settled_buys"] >= 20), key=lambda w: -report[w]["pnl"])[:COPY_WALLETS]
        for w in top:
            pool = sorted((r for r in trades[w] if r["side"] == "BUY" and r["role"] == "T" and r["token_id"] in won),
                          key=lambda t: t["timestamp"])                # taker buys: a maker fill is not a signal to follow
            step = max(1, len(pool) // COPY_SAMPLE)
            sample = pool[::step][:COPY_SAMPLE]                       # evenly over the window, not just the last days
            mids = await asyncio.gather(*(lim(mid_after(client, t["token_id"], t["timestamp"])) for t in sample))
            kept = [(t, m1, m3) for t, (m1, m3) in zip(sample, mids) if m1 is not None and m3 is not None]
            mean_size = (sum(t["size"] for t, _, _ in kept) / len(kept)) if kept else 1.0
            own, c1, c3, grp = [], [], [], []
            for t, m1, m3 in kept:                                    # weighted by size, like the P&L
                y = 1.0 if won[t["token_id"]] else 0.0; k = t["size"] / mean_size
                own.append(k * (y - t["price"])); c1.append(k * (y - m1 - HALF_SPREAD)); c3.append(k * (y - m3 - HALF_SPREAD)); grp.append(t["event_slug"])
            e0, t0 = cluster_t(own, grp); e1, t1 = cluster_t(c1, grp); e3, t3 = cluster_t(c3, grp)
            report[w]["copy"] = dict(n=len(own), sampled=len(sample), own=None if e0 is None else round(100 * e0, 2),
                                     copy_1h=None if e1 is None else round(100 * e1, 2), t_1h=None if t1 is None else round(t1, 2),
                                     copy_3h=None if e3 is None else round(100 * e3, 2), t_3h=None if t3 is None else round(t3, 2))

    prev_path = os.path.join(OUT, "latest.json")
    prev = json.load(open(prev_path)) if os.path.exists(prev_path) else None
    stamp = TODAY.isoformat()
    md = [f"# Researcher report — {stamp}", "",
          f"Weather leaderboard and the trades of the top {NWALLETS} wallets by this month's P&L, temperature markets, "
          f"last {DAYS} days (since {(NOW - timedelta(days=DAYS)).date()}). P&L and return are on markets already settled. "
          f"All fills, maker and taker (taker_only=false); 'maker %' is the share of $ bought through resting orders, bursts and timing use taker buys only. "
          f"Copy test: up to {COPY_SAMPLE} taker buys per wallet spread over the window, size-weighted; buying the same token 1 h / 3 h "
          f"later at the 5-minute price (data-api v2 prices-history) minus a {int(HALF_SPREAD*100)}c half-spread, t clustered by market. Generated by docs/research/scripts/20_researcher_wallets.py.", "",
          "## Leaderboard, weather, this month (top 10)", "", "| # | wallet | P&L | volume |", "|---|---|---|---|"]
    for r in lb["month"][:10]:
        md.append(f"| {r['rank']} | {r['user_name'][:28]} | ${r['pnl']:,.0f} | ${r['volume']:,.0f} |")
    md += ["", "## Wallets in temperature markets", "",
           "| wallet | settled buys | bought | P&L | return | 1st half | 2nd half | taker P&L | maker P&L | maker % | YES% | avg paid | sells% | bursts% | style |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for w, r in sorted(report.items(), key=lambda kv: -kv[1]["pnl"]):
        if not r["settled_buys"]:
            continue
        md.append(f"| {r['name'][:24]} | {r['settled_buys']} | ${r['bought']:,} | ${r['pnl']:,} | {r['ret']}% | ${r['pnl_h1']:,} | ${r['pnl_h2']:,} | "
                  f"${r['pnl_taker']:,} | ${r['pnl_maker']:,} | {r['maker_share']} | "
                  f"{r['yes_share']} | {r['avg_price']}c | {r['sell_pct']} | {r['burst_share']} | {', '.join(r['style']) or '—'} |")
    quiet = [r["name"] for r in report.values() if not r["settled_buys"]]
    if quiet:
        md += ["", f"Top-{NWALLETS} weather wallets with no settled temperature trades in the window (other weather markets or inactive): " + ", ".join(q[:24] for q in quiet)]
    md += ["", "## Timing of the top wallets", ""]
    for w, r in sorted(report.items(), key=lambda kv: -kv[1]["pnl"])[:6]:
        if r["settled_buys"]:
            md.append(f"- **{r['name'][:24]}** — $ bought by days before the event: {r['leads']}; local hours {r['local_hours']}; "
                      f"burst starts (UTC) {r['burst_slots_utc'] or '—'}")
    md += ["", "## Copy test", "", "| wallet | sampled buys | its own edge | copy +1 h | t | copy +3 h | t |", "|---|---|---|---|---|---|---|"]
    for w, r in report.items():
        c = r.get("copy")
        if c:
            md.append(f"| {r['name'][:24]} | {c['n']} | {c['own']}c | {c['copy_1h']}c | {c['t_1h']} | {c['copy_3h']}c | {c['t_3h']} |")
    if PRICE_FAILS:
        md += ["", f"Price lookups that failed: {PRICE_FAILS['error']} errors, {PRICE_FAILS['empty']} empty "
                   f"(of {sum(c.get('sampled', 0) for c in (r.get('copy') or {} for r in report.values()))} sampled buys)."]
    md += ["", "## Changes since the last run", ""]
    if prev:
        pw = {w: v for w, v in prev.get("wallets", {}).items()}
        new = [report[w]["name"] for w in report if w not in pw and report[w]["settled_buys"]]
        gone = [v["name"] for w, v in pw.items() if w not in report]
        md.append(f"- Last run: {prev.get('date')}. New wallets in the list: {', '.join(new) or 'none'}. Dropped out: {', '.join(gone) or 'none'}.")
        for w, r in report.items():
            if w in pw and r.get("copy") and pw[w].get("copy"):
                md.append(f"- {r['name'][:24]}: copy +1 h {pw[w]['copy'].get('copy_1h')}c → {r['copy']['copy_1h']}c")
    else:
        md.append("- First run: nothing to compare.")
    md += ["", "## Price bands of the top wallet (settled buys)", ""]
    best = max(report.values(), key=lambda r: r["pnl"])
    md += [f"{best['name']}:", "", "| price | buys | won | paid | P&L |", "|---|---|---|---|---|"]
    for b in best["bands"]:
        md.append(f"| {b['band']} | {b['buys']} | {round(100*b['won'])}% | {round(100*b['paid'],1)}c | ${b['pnl']:,} |")
    md += ["", "<!-- The Researcher adds its interpretation below this line. -->", ""]
    path = os.path.join(OUT, f"{stamp}-wallets.md")
    open(path, "w", encoding="utf-8").write("\n".join(md) + "\n")
    json.dump(dict(date=stamp, days=DAYS, wallets=report), open(prev_path, "w"), indent=1)
    print(f"wrote {path}")
    if PRICE_FAILS:
        print(f"WARNING copy test: price lookups failed {dict(PRICE_FAILS)}")
    for w, r in sorted(report.items(), key=lambda kv: -kv[1]["pnl"])[:8]:
        print(f"  {r['name'][:22]:22s} pnl ${r['pnl']:>8,} ret {r['ret']}% h1 ${r['pnl_h1']:,} h2 ${r['pnl_h2']:,} style {r['style']} copy {r.get('copy')}")


asyncio.run(main())
