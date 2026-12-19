"""How fast do two candidate sources publish? (R-2026-12-19b)

`54_` found two kinds of fast traders:
- group 1 acts 0.5–1.9 min after a report's observation time, while
  aviationweather receives the report 3.4–6.1 min after it;
- group 2 in Tokyo trades at minutes 7–9 of the 10-minute cycle.

This measures the two candidates the owner allowed on 19.12, using each file's
own Last-Modified time (the moment the server changed it), polled politely.

* `tgftp`: NOAA's raw METAR files (tgftp.nws.noaa.gov/data/observations/metar/
  stations/<ICAO>.TXT), one small GET per station every `every` seconds.
  Records (obs time, Last-Modified). `compare` then adds aviationweather's
  receiptTime for the same reports.
* `amedas`: JMA AMeDAS `latest_time.txt`. Records the publication time
  (Last-Modified) of each 10-minute data time.

    python -I 55_source_latency.py tgftp  <OUT> <minutes> <every_s> ICAO [ICAO …]
    python -I 55_source_latency.py amedas <OUT> <minutes>
    python -I 55_source_latency.py compare <OUT>
"""
import csv
import email.utils
import json
import os
import re
import statistics as st
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone

UA = {"User-Agent": "research-script (weather study)"}


def _get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        lm = r.headers.get("Last-Modified")
        return r.read().decode("latin1"), (email.utils.parsedate_to_datetime(lm).timestamp() if lm else None)


def tgftp(out, minutes, every, *icaos):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "tgftp.csv")
    seen = set()
    new = not os.path.exists(path)
    w = csv.writer(open(path, "a", newline=""))
    if new:
        w.writerow(["icao", "obs_ts", "last_modified", "seen_at", "raw"])
    end = time.time() + 60 * float(minutes)
    while time.time() < end:
        for icao in icaos:
            try:
                body, lm = _get(f"https://tgftp.nws.noaa.gov/data/observations/metar/stations/{icao}.TXT")
            except Exception as e:  # noqa: BLE001
                print(f"  {icao}: {e}", flush=True)
                continue
            lines = body.strip().splitlines()
            if len(lines) < 2:
                continue
            obs = datetime.strptime(lines[0].strip(), "%Y/%m/%d %H:%M").replace(tzinfo=timezone.utc).timestamp()
            if (icao, obs) in seen:
                continue
            seen.add((icao, obs))
            w.writerow([icao, int(obs), lm, int(time.time()), lines[1].strip()])
            print(f"  {icao} obs {datetime.fromtimestamp(obs, timezone.utc):%H:%M} → file updated "
                  f"{(lm - obs) / 60 if lm else float('nan'):+.2f} min", flush=True)
            time.sleep(0.3)
        time.sleep(float(every))


def amedas(out, minutes):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "amedas.csv")
    new = not os.path.exists(path)
    w = csv.writer(open(path, "a", newline=""))
    if new:
        w.writerow(["data_time", "last_modified", "seen_at"])
    last = None
    end = time.time() + 60 * float(minutes)
    while time.time() < end:
        try:
            body, lm = _get("https://www.jma.go.jp/bosai/amedas/data/latest_time.txt")
        except Exception as e:  # noqa: BLE001
            print(f"  {e}", flush=True)
            time.sleep(30)
            continue
        if body.strip() != last:
            last = body.strip()
            dt = datetime.fromisoformat(last).timestamp()
            w.writerow([last, lm, int(time.time())])
            print(f"  data {last} → published {(lm - dt) / 60 if lm else float('nan'):+.2f} min after its time",
                  flush=True)
        time.sleep(20)


def compare(out):
    rows = list(csv.DictReader(open(os.path.join(out, "tgftp.csv"))))
    by = defaultdict(list)
    for r in rows:
        by[r["icao"]].append(r)
    lag_t, lag_a, res = [], [], []
    for icao, rs in sorted(by.items()):
        url = f"https://aviationweather.gov/api/data/metar?ids={icao}&format=json&hours=6"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                aw = json.loads(r.read() or b"[]")
        except Exception:  # noqa: BLE001
            aw = []
        rcpt = {}
        for x in aw:
            if x.get("receiptTime"):
                rcpt[int(x["obsTime"])] = datetime.fromisoformat(x["receiptTime"].replace(" ", "T").replace("Z", "")
                                                                  ).replace(tzinfo=timezone.utc).timestamp()
        for r in rs:
            o, lm = int(r["obs_ts"]), float(r["last_modified"]) if r["last_modified"] else None
            if lm is None or o not in rcpt or re.match(r"^SPECI", r["raw"]):
                continue
            res.append((icao, (lm - o) / 60, (rcpt[o] - o) / 60))
            lag_t.append((lm - o) / 60)
            lag_a.append((rcpt[o] - o) / 60)
        time.sleep(0.5)
    print(f"{len(res)} reports seen on both (minutes after the observation):")
    print(f"  tgftp file updated: median {st.median(lag_t):+.2f}   aviationweather receipt: median {st.median(lag_a):+.2f}"
          f"   tgftp − aviationweather: median {st.median(t - a for _, t, a in res):+.2f}")
    per = defaultdict(list)
    for icao, t, a in res:
        per[icao].append((t, a))
    for icao, v in sorted(per.items()):
        print(f"  {icao}: n{len(v)}  tgftp {st.median(x[0] for x in v):+5.2f}  aviationweather {st.median(x[1] for x in v):+5.2f}")


if __name__ == "__main__":
    a = sys.argv
    {"tgftp": lambda: tgftp(a[2], a[3], a[4], *a[5:]), "amedas": lambda: amedas(a[2], a[3]),
     "compare": lambda: compare(a[2])}[a[1]]()
