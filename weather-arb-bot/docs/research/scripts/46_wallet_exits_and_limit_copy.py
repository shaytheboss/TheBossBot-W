"""R-2026-12-22b: (1) do the December winners hold to settlement or exit after a
trigger? (2) would a resting limit buy at the price THEY paid, placed after
their fill, have made money (it fills only sometimes)?

Usage:
    python -I 46_wallet_exits_and_limit_copy.py <DATA>

<DATA>/dd/<key>.json must exist (written by 45_wallet_deep_dive.py step 1:
{"taker": [...], "all": [...]} fills of the last 14 days). This script adds
<DATA>/dd/<key>_activity.json (MERGE / REDEEM / CONVERSION) and caches market
tapes in <DATA>/tape/. Public endpoints only. ~20-40 min (market tapes).

(1) Exits, per token the wallet first bought inside the window, on settled
    events: shares bought, sold before settlement, merged (YES+NO -> $1), and
    held to settlement. Each sell: role (resting ask = maker, or hitting the
    bid = taker), hours after the first buy, price vs the average buy price,
    whether the token went on to win, and the price move since the buy.
(2) Limit copy: for up to SAMPLE taker buys per operator, place a buy for the
    same token at L = their average fill price, DELAY after their fill, valid
    until VALID. It fills the first time the market tape prints that token
    (or 1 - price on the other token) strictly below L ("sure": we would be
    ahead in price priority) / at or below L ("optimistic": ignores the queue).
    Filled -> settlement - L. No fee (makers pay none). t clustered by event.
"""
import asyncio, collections, json, math, os, random, sys, time
from datetime import datetime, timezone
import httpx

DATA = "https://data-api.polymarket.com/v2"
GAMMA = "https://gamma-api.polymarket.com"
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
OPS = {"operator (0xeb1b3e + 0x65f722)": ["eb1b", "65f7"], "0x51dbdd": ["51db"]}
ADDR = {"eb1b": "0xeb1b3ef2729ab7be83e1337ec81f24467c7f87c0", "65f7": "0x65f7226a82e093e5115e47ec2f4f7e733cd28b98",
        "51db": "0x51dbdd2b19427dc8e88bb15a4046a38d8427f9b3"}
SAMPLE = 300
DELAYS = (60, 600, 3600)                 # seconds after their fill
VALIDS = (6 * 3600, None)                # 6 h, or until the market's last print


async def get(c, url, p, tries=6):
    for k in range(tries):
        try:
            r = await c.get(url, params=p)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 500, 502, 503, 504):
                await asyncio.sleep(2 ** k); continue
            return None
        except Exception:
            await asyncio.sleep(2 ** k)
    return None


async def pages(c, url, p, stop=None, maxpages=200):
    out, cur = [], None
    for _ in range(maxpages):
        q = dict(p, limit=1000)
        if cur:
            q["cursor"] = cur
        j = await get(c, url, q)
        d = (j or {}).get("data") or []
        out += d
        cur = ((j or {}).get("pagination") or {}).get("next_cursor")
        if not d or not ((j or {}).get("pagination") or {}).get("has_more") or (stop and min(x["timestamp"] for x in d) < stop):
            break
    return out


async def settle(c, slug, sem):
    async with sem:
        j = await get(c, f"{GAMMA}/events", {"slug": slug, "limit": 1})
    res, toks_of = {}, {}
    try:
        e = j[0]
    except Exception:
        return slug, res, toks_of
    for m in e.get("markets", []):
        try:
            toks = json.loads(m["clobTokenIds"]); pr = [float(x) for x in json.loads(m["outcomePrices"])]
        except Exception:
            continue
        toks_of[m.get("conditionId")] = toks
        if m.get("closed") and min(pr) <= 0.01 and max(pr) >= 0.99:
            for t, p in zip(toks, pr):
                res[t] = 1.0 if p >= 0.99 else 0.0
    return slug, res, toks_of


def cl_t(vals, groups):
    n = len(vals)
    if n < 10:
        return (sum(vals) / n if n else None), None
    m = sum(vals) / n; ag = collections.defaultdict(lambda: [0.0, 0])
    for v, g in zip(vals, groups):
        ag[g][0] += v; ag[g][1] += 1
    G = len(ag)
    if G < 5:
        return m, None
    se = math.sqrt(G / (G - 1) * sum((s - cn * m) ** 2 for s, cn in ag.values())) / n
    return m, (m / se if se else None)


def q(xs, f):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(f * len(xs)))] if xs else None


async def main():
    os.chdir(ROOT); os.makedirs("tape", exist_ok=True)
    random.seed(7)
    D = {k: json.load(open(f"dd/{k}.json")) for k in ADDR}
    since = min(x["timestamp"] for k in D for x in D[k]["all"])
    sem = asyncio.Semaphore(10)
    async with httpx.AsyncClient(timeout=60) as c:
        # activity: merges, redeems, conversions
        A = {}
        for k, w in ADDR.items():
            fn = f"dd/{k}_activity.json"
            if not os.path.exists(fn):
                json.dump(await pages(c, f"{DATA}/activity", {"user": w}, stop=since), open(fn, "w"))
            A[k] = [x for x in json.load(open(fn)) if x["timestamp"] >= since]
        slugs = {x["event_slug"] for k in D for x in D[k]["all"] if "highest-temperature" in x["event_slug"]}
        R = await asyncio.gather(*[settle(c, s, sem) for s in slugs])
        S = {s: r for s, r, _ in R}
        TOKS = {}
        for _, _, t in R:
            TOKS.update(t)
        won = {}
        for r in S.values():
            won.update(r)
        comp = {}
        for toks in TOKS.values():
            if len(toks) == 2:
                comp[toks[0]] = toks[1]; comp[toks[1]] = toks[0]

        print("=" * 30, "(1) EXITS", "=" * 30)
        for name, keys in OPS.items():
            fills = [dict(x, w=k) for k in keys for x in D[k]["all"] if x["token_id"] in won]
            tk = {(x["transaction_hash"], x["token_id"], x["side"]) for k in keys for x in D[k]["taker"]}
            first_ts = {}
            for x in sorted(fills, key=lambda z: z["timestamp"]):
                first_ts.setdefault((x["w"], x["token_id"]), (x["timestamp"], x["side"]))
            # only positions opened inside the window (first fill is a BUY, not in the first day)
            ok = {key for key, (ts, side) in first_ts.items() if side == "BUY" and ts >= since + 86400}
            pos = collections.defaultdict(lambda: dict(b=0.0, bc=0.0, s=0.0, sc=0.0, m=0.0))
            for x in fills:
                key = (x["w"], x["token_id"])
                if key not in ok:
                    continue
                if x["side"] == "BUY":
                    pos[key]["b"] += x["size"]; pos[key]["bc"] += x["size"] * x["price"]
                else:
                    pos[key]["s"] += x["size"]; pos[key]["sc"] += x["size"] * x["price"]
            merged_cond = collections.Counter()
            conv = 0
            for k in keys:
                for x in A[k]:
                    if x["type"] == "MERGE":
                        merged_cond[(k, x["condition_id"])] += x.get("size") or 0
                    elif x["type"] == "CONVERSION":
                        conv += 1
            for (k, cid), sz in merged_cond.items():          # a merge removes `sz` of each side
                for t in TOKS.get(cid, []):
                    if (k, t) in pos:
                        pos[(k, t)]["m"] += sz
            B = sum(p["b"] for p in pos.values()); Sx = sum(p["s"] for p in pos.values())
            M = sum(min(p["m"], max(0.0, p["b"] - p["s"])) for p in pos.values())
            print(f"\n{name}: {len(pos)} positions opened in the window, {B:,.0f} shares bought")
            print(f"  sold before settlement {100*Sx/B:.1f}% | merged (YES+NO -> $1) {100*M/B:.1f}% | held to settlement {100*(B-Sx-M)/B:.1f}%  (CONVERSIONs not valued: {conv})")
            npos_sold = sum(1 for p in pos.values() if p["s"] > 0)
            print(f"  positions with any sell: {npos_sold} of {len(pos)} ({100*npos_sold/len(pos):.0f}%)")
            # merged pairs: what did the pair cost?
            pair = []
            for (k, cid), sz in merged_cond.items():
                ts = TOKS.get(cid, [])
                if len(ts) == 2 and all((k, t) in pos and pos[(k, t)]["b"] > 0 for t in ts):
                    pair.append((sum(pos[(k, t)]["bc"] / pos[(k, t)]["b"] for t in ts), sz))
            if pair:
                w = sum(s for _, s in pair)
                print(f"  merged markets with both legs bought in window: {len(pair)}; avg cost of a YES+NO pair {100*sum(c*s for c, s in pair)/w:.1f}c -> locked {100*(1-sum(c*s for c, s in pair)/w):.1f}c per pair")
            sells = []
            for x in fills:
                key = (x["w"], x["token_id"])
                if x["side"] != "SELL" or key not in ok or pos[key]["b"] == 0:
                    continue
                avg = pos[key]["bc"] / pos[key]["b"]
                sells.append(dict(role="T" if (x["transaction_hash"], x["token_id"], "SELL") in tk else "M",
                                  h=(x["timestamp"] - first_ts[key][0]) / 3600, d=x["price"] - avg, size=x["size"],
                                  won=won[x["token_id"]], px=x["price"]))
            if sells:
                tot = sum(s["size"] for s in sells)
                for role in "TM":
                    ss = [s for s in sells if s["role"] == role]
                    if not ss:
                        continue
                    sz = sum(s["size"] for s in ss)
                    up = sum(s["size"] for s in ss if s["d"] > 0.005) / sz; dn = sum(s["size"] for s in ss if s["d"] < -0.005) / sz
                    wn = sum(s["size"] for s in ss if s["won"]) / sz
                    gain = sum(s["size"] * s["d"] for s in ss); later = sum(s["size"] * (s["won"] - s["px"]) for s in ss)
                    print(f"  sells as {'taker (hit the bid)' if role=='T' else 'maker (resting ask)'}: {len(ss)} fills, {100*sz/tot:.0f}% of shares sold | "
                          f"above buy price {100*up:.0f}%, below {100*dn:.0f}% | median {q([s['d'] for s in ss],.5)*100:+.1f}c vs avg buy | "
                          f"hours after first buy: median {q([s['h'] for s in ss],.5):.1f}, p10 {q([s['h'] for s in ss],.1):.2f}, p90 {q([s['h'] for s in ss],.9):.1f} | "
                          f"sold tokens that later WON {100*wn:.0f}% | realised vs buy ${gain:,.0f}; holding instead would have added ${later:,.0f}")

        print("\n" + "=" * 30, "(2) LIMIT BUY AT THEIR PRICE", "=" * 30)
        for name, keys in OPS.items():
            pool = [dict(x, w=k) for k in keys for x in D[k]["taker"] if x["side"] == "BUY" and x["token_id"] in won]
            smp = random.sample(pool, min(SAMPLE, len(pool)))
            conds = sorted({x["condition_id"] for x in smp})

            async def tape(cid):
                fn = f"tape/{cid}.json"
                if not os.path.exists(fn):
                    async with sem:
                        rows = await pages(c, f"{DATA}/trades", {"condition": cid, "taker_only": "false"})
                    json.dump([(r["timestamp"], r["token_id"], r["price"], r["proxy_wallet"]) for r in rows], open(fn, "w"))
                return cid, json.load(open(fn))
            T = dict(await asyncio.gather(*[tape(cid) for cid in conds]))
            print(f"\n{name}: {len(smp)} sampled taker buys in {len(conds)} markets (their own result on this sample: "
                  f"{100*sum(x['size']*(won[x['token_id']]-x['price']) for x in smp)/sum(x['size']*x['price'] for x in smp):+.1f}% on $)")
            for delay in DELAYS:
                for valid in VALIDS:
                    for mode in ("sure", "optimistic"):
                        res, grp, waits, nfill = [], [], [], 0
                        for x in smp:
                            L = x["price"]; t0 = x["timestamp"] + delay; t1 = t0 + valid if valid else 1e12
                            me = {ADDR[k] for k in keys}
                            fill = None
                            for ts, tok, p, who in sorted(T[x["condition_id"]]):
                                if ts < t0 or ts > t1 or who in me:
                                    continue
                                px = p if tok == x["token_id"] else (1 - p if comp.get(tok) == x["token_id"] else None)
                                if px is None:
                                    continue
                                if (px < L - 1e-6) if mode == "sure" else (px <= L + 1e-6):
                                    fill = ts; break
                            if fill:
                                nfill += 1; res.append(100 * (won[x["token_id"]] - L)); grp.append(x["event_slug"]); waits.append((fill - x["timestamp"]) / 3600)
                        m, t = cl_t(res, grp)
                        print(f"  place +{delay//60:>3} min, valid {'6 h' if valid else 'to close':8s} {mode:10s}: filled {nfill}/{len(smp)} ({100*nfill/len(smp):.0f}%), "
                              f"P&L per filled share {m if m is None else round(m,2)}c (t {None if t is None else round(t,2)}), "
                              f"wins {100*sum(1 for r in res if r>0)/max(1,len(res)):.0f}%, median wait {q(waits,.5) and round(q(waits,.5),1)} h")
            # the ones that never fill: what were they worth?
            nf = []
            for x in smp:
                L = x["price"]; t0 = x["timestamp"] + 60
                hit = any(ts >= t0 and ((tok == x["token_id"] and p <= L) or (comp.get(tok) == x["token_id"] and 1 - p <= L))
                          for ts, tok, p, who in T[x["condition_id"]] if who not in {ADDR[k] for k in keys})
                if not hit:
                    nf.append(100 * (won[x["token_id"]] - L))
            print(f"  never touched again (+1 min, to close): {len(nf)} buys, their P&L {sum(nf)/max(1,len(nf)):.1f}c per share, won {100*sum(1 for r in nf if r>0)/max(1,len(nf)):.0f}%")


asyncio.run(main())
