"""R-2026-12-22a: what the December temperature winners actually do, and why
copying them fails.

Wallets: 0xeb1b3ef2729ab7be83e1337ec81f24467c7f87c0, 0x65f7226a82e093e5115e47ec2f4f7e733cd28b98,
0x51dbdd2b19427dc8e88bb15a4046a38d8427f9b3 (no public profile names).

Usage (from any folder; writes <DATA>/dd/*.json and prints the results):
    python -I 45_wallet_deep_dive.py <DATA>

Steps, in the order they run (each was a separate script in the session that
produced the entry; concatenated here unchanged apart from the folder):
  1. pull   - the wallets' trades over the last 14 days, twice: the data-api v2
              default (TAKER fills only) and with taker_only=false (all fills).
              A fill in the second set and not the first is a MAKER fill.
  2. deep   - P&L at settlement by role (taker/maker) and side, markets with
              both YES and NO bought, UTC timing, burst gaps, multi-level sweeps,
              the 1-minute price path around 150 sampled buys per role
              (-10 min, +1, +5, +15, +60 min vs 1 min before), days ahead, cities.
  3. deep2  - taker $ and settled return inside ECMWF / GFS release windows,
              YES vs NO, fill size; event overlap of the two large wallets.
  4. deep3  - which wallet takes each city-day.
  5. deep4  - P&L per event with a per-event t, by role.
Public endpoints only (data-api v2 /trades, /prices-history; Gamma /events).
"""
import os, sys
os.chdir(sys.argv[1] if len(sys.argv) > 1 else ".")
os.makedirs("dd", exist_ok=True)

# ---------------- step: pull ----------------
def _pull():
    import httpx, json, time, sys
    c=httpx.Client(timeout=60)
    since=int(time.time()-14*86400)
    W={"eb1b":"0xeb1b3ef2729ab7be83e1337ec81f24467c7f87c0","65f7":"0x65f7226a82e093e5115e47ec2f4f7e733cd28b98","51db":"0x51dbdd2b19427dc8e88bb15a4046a38d8427f9b3"}
    def pull(w,extra):
      out=[];cur=None
      for _ in range(80):
        p={"user":w,"limit":1000,**extra}
        if cur:p["cursor"]=cur
        for k in range(5):
          try:
            r=c.get("https://data-api.polymarket.com/v2/trades",params=p)
            if r.status_code==200: break
          except Exception: pass
          time.sleep(2**k)
        j=r.json(); d=j.get("data") or []
        out+=d; cur=(j.get("pagination") or {}).get("next_cursor")
        if not d or min(x["timestamp"] for x in d)<since or not (j.get("pagination") or {}).get("has_more"):break
      return [x for x in out if x["timestamp"]>=since]
    for k,w in W.items():
      t=pull(w,{}); a=pull(w,{"taker_only":"false"})
      json.dump({"taker":t,"all":a},open(f"dd/{k}.json","w"))
      tx={x["transaction_hash"]+x["token_id"] for x in t}
      print(k,"taker",len(t),"all",len(a),"$taker",round(sum(x["size"]*x["price"] for x in t)),"$all",round(sum(x["size"]*x["price"] for x in a)))

# ---------------- step: deep ----------------
def _deep():
    import httpx, json, asyncio, random, math, collections, time
    from datetime import datetime, timezone
    DATA="https://data-api.polymarket.com/v2"; GAMMA="https://gamma-api.polymarket.com"
    K=["eb1b","65f7","51db"]
    async def get(c,u,p,tries=5):
      for k in range(tries):
        try:
          r=await c.get(u,params=p)
          if r.status_code==200: return r.json()
          if r.status_code in (429,500,502,503,504): await asyncio.sleep(2**k); continue
          return None
        except Exception: await asyncio.sleep(2**k)
    async def settle(c,slug,sem):
      async with sem:
        j=await get(c,f"{GAMMA}/events",{"slug":slug,"limit":1})
      res={}
      if j:
        e=j[0] if isinstance(j,list) and j else (j if isinstance(j,dict) else None)
        for m in (e or {}).get("markets",[]):
          try: toks=json.loads(m["clobTokenIds"]); pr=[float(x) for x in json.loads(m["outcomePrices"])]
          except Exception: continue
          if m.get("closed") and min(pr)<=0.01 and max(pr)>=0.99:
            for t,p in zip(toks,pr): res[t]=1.0 if p>=0.99 else 0.0
      return slug,res
    async def path(c,tok,ts,sem):
      async with sem:
        j=await get(c,f"{DATA}/prices-history",{"token_id":tok,"start":ts-1800,"end":ts+3900,"bucket_seconds":60})
      h=[(x["timestamp"],x["price"]) for x in ((j or {}).get("data") or []) if x.get("resolution_seconds")!=0]
      def at(t,maxgap=900):
        b=[p for tt,p in h if tt<=t]; bt=[tt for tt,p in h if tt<=t]
        return b[-1] if b and t-bt[-1]<=maxgap else None
      return {"pre":at(ts-60),"pre10":at(ts-600,1800),"p1":at(ts+60),"p5":at(ts+300),"p15":at(ts+900),"p60":at(ts+3600)}
    def cl_t(vals,groups):
      n=len(vals)
      if n<10: return None,None
      m=sum(vals)/n; ag=collections.defaultdict(lambda:[0,0])
      for v,g in zip(vals,groups): ag[g][0]+=v; ag[g][1]+=1
      G=len(ag)
      if G<5: return m,None
      se=math.sqrt(G/(G-1)*sum((s-cn*m)**2 for s,cn in ag.values()))/n
      return m,(m/se if se else None)
    async def main():
      random.seed(1)
      D={k:json.load(open(f"dd/{k}.json")) for k in K}
      for k in K:
        tk={(x["transaction_hash"],x["token_id"],x["side"]) for x in D[k]["taker"]}
        for x in D[k]["all"]: x["role"]="T" if (x["transaction_hash"],x["token_id"],x["side"]) in tk else "M"
      slugs={x["event_slug"] for k in K for x in D[k]["all"] if "highest-temperature" in x["event_slug"]}
      sem=asyncio.Semaphore(12)
      async with httpx.AsyncClient(timeout=60) as c:
        S=dict(await asyncio.gather(*[settle(c,s,sem) for s in slugs]))
        print("events",len(slugs),"settled",sum(1 for v in S.values() if v))
        out={}
        for k in K:
          A=[x for x in D[k]["all"] if "highest-temperature" in x["event_slug"]]
          print(f"\n===== {k}  fills {len(A)}")
          # role x side
          for role in "TM":
            for side in ("BUY","SELL"):
              f=[x for x in A if x["role"]==role and x["side"]==side]
              st=[x for x in f if x["token_id"] in S.get(x["event_slug"],{})]
              cost=sum(x["size"]*x["price"] for x in st); val=sum(x["size"]*S[x["event_slug"]][x["token_id"]] for x in st)
              pnl=(val-cost) if side=="BUY" else (cost-val)
              print(f" {role} {side}: fills {len(f)} ${sum(x['size']*x['price'] for x in f):,.0f} | settled {len(st)} ${cost:,.0f} pnl ${pnl:,.0f} ({100*pnl/cost if cost else 0:.1f}%) avg px {100*sum(x['price'] for x in f)/max(1,len(f)):.1f}c")
          # markets where both YES and NO bought
          byc=collections.defaultdict(set)
          for x in A:
            if x["side"]=="BUY": byc[x["condition_id"]].add(x["outcome"])
          print(" markets bought both sides:",sum(1 for v in byc.values() if len(v)==2),"/",len(byc))
          # UTC 20-min bins for taker buys ($)
          tb=[x for x in A if x["role"]=="T" and x["side"]=="BUY"]
          bins=collections.Counter()
          for x in tb:
            d=datetime.fromtimestamp(x["timestamp"],timezone.utc); bins[f"{d.hour:02d}:{(d.minute//20)*20:02d}"]+=x["size"]*x["price"]
          tot=sum(bins.values()); print(" taker $ by UTC 20-min bin (top 12):",[(b,round(100*v/tot)) for b,v in bins.most_common(12)])
          mb=[x for x in A if x["role"]=="M"]
          bins=collections.Counter()
          for x in mb:
            d=datetime.fromtimestamp(x["timestamp"],timezone.utc); bins[f"{d.hour:02d}"]+=x["size"]*x["price"]
          tot=sum(bins.values()) or 1; print(" maker $ by UTC hour:",sorted([(b,round(100*v/tot)) for b,v in bins.items()]))
          # burst speed: seconds between consecutive taker fills
          ts=sorted(x["timestamp"] for x in tb); gaps=[b-a for a,b in zip(ts,ts[1:])]
          if gaps: print(" taker gap median s:",sorted(gaps)[len(gaps)//2], " share <5s:",round(100*sum(g<5 for g in gaps)/len(gaps)))
          # fractional price share (multi-level sweep)
          print(" taker buys w/ non-tick avg price %:",round(100*sum(abs(x["price"]*1000-round(x["price"]*1000))>1e-3 for x in tb)/max(1,len(tb))))
          # price paths: sample 150 taker buys and 150 maker buys
          for role,pool in (("T",tb),("M",[x for x in mb if x["side"]=="BUY"])):
            smp=random.sample(pool,min(150,len(pool)))
            P=await asyncio.gather(*[path(c,x["token_id"],x["timestamp"],sem) for x in smp])
            rows=[(x,p) for x,p in zip(smp,P) if p["pre"] is not None]
            res={}
            for h in ("pre10","p1","p5","p15","p60"):
              v=[(p[h]-p["pre"])*100 for x,p in rows if p[h] is not None]; g=[x["condition_id"] for x,p in rows if p[h] is not None]
              m,t=cl_t(v,g); res[h]=(round(m,2) if m is not None else None, round(t,2) if t else None, len(v))
            paid=[(x["price"]-p["pre"])*100 for x,p in rows]
            print(f" {role} buys price path vs price 1 min before (c, t, n): {res}; paid vs pre: {sum(paid)/max(1,len(paid)):.2f}c")
          # days ahead (UTC date vs event date) for taker $
          da=collections.Counter()
          for x in tb:
            try: ed=datetime.strptime(x["event_slug"].rsplit("-on-",1)[1],"%B-%d-%Y").date()
            except Exception: continue
            da[(ed-datetime.fromtimestamp(x["timestamp"],timezone.utc).date()).days]+=x["size"]*x["price"]
          print(" taker $ by days ahead:",{d:round(v) for d,v in sorted(da.items())})
          cities=collections.Counter(x["event_slug"].split("in-")[1].split("-on-")[0] for x in tb)
          print(" taker cities:",len(cities),cities.most_common(8))
        # overlap eb1b vs 65f7: same token within 120 s
        a=[(x["token_id"],x["timestamp"]) for x in D["eb1b"]["taker"]]; b=collections.defaultdict(list)
        for x in D["65f7"]["taker"]: b[x["token_id"]].append(x["timestamp"])
        same=sum(1 for t,s in a if any(abs(s-u)<=120 for u in b.get(t,[])))
        print("\neb1b taker fills with a 65f7 taker fill same token ±120s:",same,"/",len(a))
        tok_a={t for t,_ in a}; print(" shared tokens",len(tok_a & set(b)),"of",len(tok_a),len(b))
    asyncio.run(main())

# ---------------- step: deep2 ----------------
def _deep2():
    import json, collections, httpx, asyncio
    from datetime import datetime, timezone
    D={k:json.load(open(f"dd/{k}.json")) for k in ["eb1b","65f7"]}
    WIN={"ECMWF 00z (06:40-08:20)":[(400,500)],"ECMWF 06z (12:40-13:59)":[(760,840)],"ECMWF 12z (18:40-20:00)":[(1120,1200)],"ECMWF 18z (00:40-01:59)":[(40,120)],
         "GFS (03:20-04:20, 09:20-10:20, 15:20-16:20, 21:20-22:20)":[(200,260),(560,620),(920,980),(1280,1340)]}
    def win(ts):
      d=datetime.fromtimestamp(ts,timezone.utc); m=d.hour*60+d.minute
      for k,rs in WIN.items():
        if any(a<=m<b for a,b in rs): return k
      return "other"
    # settlement from earlier run is not cached; re-fetch minimal
    async def main():
      slugs={x["event_slug"] for k in D for x in D[k]["taker"]}
      async with httpx.AsyncClient(timeout=60) as c:
        sem=asyncio.Semaphore(12)
        async def s(slug):
          async with sem:
            r=await c.get("https://gamma-api.polymarket.com/events",params={"slug":slug,"limit":1})
          res={}
          try:
            e=r.json()[0]
            for m in e["markets"]:
              toks=json.loads(m["clobTokenIds"]); pr=[float(x) for x in json.loads(m["outcomePrices"])]
              if m.get("closed") and min(pr)<=0.01 and max(pr)>=0.99:
                for t,p in zip(toks,pr): res[t]=1.0 if p>=0.99 else 0.0
          except Exception: pass
          return slug,res
        S=dict(await asyncio.gather(*[s(x) for x in slugs]))
      for k in D:
        T=[x for x in D[k]["taker"] if x["side"]=="BUY"]; tot=sum(x["size"]*x["price"] for x in T)
        agg=collections.defaultdict(lambda:[0,0,0])
        for x in T:
          w=win(x["timestamp"]); agg[w][0]+=x["size"]*x["price"]
          r=S.get(x["event_slug"],{})
          if x["token_id"] in r: agg[w][1]+=x["size"]*x["price"]; agg[w][2]+=x["size"]*r[x["token_id"]]
        share_time={k2:round(100*sum((b-a) for a,b in rs)/1440) for k2,rs in WIN.items()}
        print(f"\n{k}: taker $ {tot:,.0f}")
        for w,(usd,cost,val) in sorted(agg.items(),key=lambda z:-z[1][0]):
          print(f"  {w:55s} {100*usd/tot:4.0f}% of $ (window = {share_time.get(w,'rest')}% of day)  settled ret {100*(val-cost)/cost if cost else 0:5.1f}%  on ${cost:,.0f}")
        # YES/NO split and return
        for o in ("Yes","No"):
          f=[x for x in T if x["outcome"]==o]; st=[x for x in f if x["token_id"] in S.get(x["event_slug"],{})]
          cost=sum(x["size"]*x["price"] for x in st); val=sum(x["size"]*S[x["event_slug"]][x["token_id"]] for x in st)
          print(f"  {o}: {len(f)} fills ${sum(x['size']*x['price'] for x in f):,.0f}, settled ret {100*(val-cost)/cost:.1f}%  avg px {100*sum(x['price'] for x in f)/len(f):.0f}c")
        sz=sorted(x["size"]*x["price"] for x in T); print("  fill $ median",round(sz[len(sz)//2]),"p90",round(sz[int(.9*len(sz))]),"max",round(sz[-1]))
      ea={x["event_slug"] for x in D["eb1b"]["all"]}; eb={x["event_slug"] for x in D["65f7"]["all"]}
      print("\nevents eb1b",len(ea),"65f7",len(eb),"shared",len(ea&eb))
      ca=collections.Counter(x["event_slug"].split("in-")[1].split("-on-")[0] for x in D["eb1b"]["all"]); cb=collections.Counter(x["event_slug"].split("in-")[1].split("-on-")[0] for x in D["65f7"]["all"])
      print("cities only eb1b",sorted(set(ca)-set(cb)),"only 65f7",sorted(set(cb)-set(ca)),"both",len(set(ca)&set(cb)))
      # same city same day?
      da={(x["event_slug"]) for x in D["eb1b"]["all"]}
      sh=collections.Counter()
      for e in ea&eb: sh[e.split("in-")[1].split("-on-")[0]]+=1
      print("shared events by city",sh.most_common(10))
    asyncio.run(main())

# ---------------- step: deep3 ----------------
def _deep3():
    import json, collections, httpx, math
    from datetime import datetime
    D={k:json.load(open(f"dd/{k}.json")) for k in ["eb1b","65f7"]}
    own={}
    for k in D:
      for x in D[k]["all"]: own.setdefault(x["event_slug"],set()).add(k)
    # per city: which dates
    pat=collections.Counter()
    for e,ks in own.items():
      try: d=datetime.strptime(e.rsplit("-on-",1)[1],"%B-%d-%Y").date()
      except Exception: continue
      k=list(ks)[0]; pat[(k,d.toordinal()%2)]+=1
    print("date parity:",dict(pat))
    # city x date grid for 3 cities
    for city in ["dallas","london","shanghai","atlanta"]:
      row=sorted((datetime.strptime(e.rsplit("-on-",1)[1],"%B-%d-%Y").date().day,list(ks)[0]) for e,ks in own.items() if f"in-{city}-on-" in e)
      print(city,row)

# ---------------- step: deep4 ----------------
def _deep4():
    import json, collections, httpx, asyncio, math
    D={k:json.load(open(f"dd/{k}.json")) for k in ["eb1b","65f7","51db"]}
    async def main():
      slugs={x["event_slug"] for k in D for x in D[k]["all"] if "highest-temperature" in x["event_slug"]}
      async with httpx.AsyncClient(timeout=60) as c:
        sem=asyncio.Semaphore(12)
        async def s(slug):
          async with sem:
            try: r=await c.get("https://gamma-api.polymarket.com/events",params={"slug":slug,"limit":1}); e=r.json()[0]
            except Exception: return slug,{}
          res={}
          for m in e.get("markets",[]):
            try: toks=json.loads(m["clobTokenIds"]); pr=[float(x) for x in json.loads(m["outcomePrices"])]
            except Exception: continue
            if m.get("closed") and min(pr)<=0.01 and max(pr)>=0.99:
              for t,p in zip(toks,pr): res[t]=1.0 if p>=0.99 else 0.0
          return slug,res
        S=dict(await asyncio.gather(*[s(x) for x in slugs]))
      tk={k:{(x["transaction_hash"],x["token_id"],x["side"]) for x in D[k]["taker"]} for k in D}
      for k in D:
        for role in ("T","M","all"):
          ev=collections.defaultdict(lambda:[0.0,0.0])
          for x in D[k]["all"]:
            r=S.get(x["event_slug"],{})
            if x["token_id"] not in r: continue
            isT=(x["transaction_hash"],x["token_id"],x["side"]) in tk[k]
            if role=="T" and not isT or role=="M" and isT: continue
            cost=x["size"]*x["price"]; val=x["size"]*r[x["token_id"]]
            pnl=val-cost if x["side"]=="BUY" else cost-val
            ev[x["event_slug"]][0]+=pnl; ev[x["event_slug"]][1]+=cost
          p=[v[0] for v in ev.values()]; n=len(p); m=sum(p)/n; sd=math.sqrt(sum((a-m)**2 for a in p)/(n-1))
          pos=sum(1 for a in p if a>0)
          print(f"{k} {role:3s}: events {n}, P&L ${sum(p):,.0f} on ${sum(v[1] for v in ev.values()):,.0f}, per-event t {m/(sd/math.sqrt(n)):.2f}, events won {100*pos/n:.0f}%")
    asyncio.run(main())

if __name__ == "__main__":
    _pull()
    _deep()
    _deep2()
    _deep3()
    _deep4()
