"""Live: how long after its time does NEA's Changi reading appear, vs the WSSS METAR? (R-2026-11-29j)

The Challenger's third condition for a live sensor feed: the reading must reach
us well before the report that the market waits for (median lead ≥ 10 min).
Polls data.gov.sg's real-time air temperature (station S24) and aviationweather
for WSSS every 30 s; records when each S24 minute and each METAR is first seen.
`analyse` prints the S24 publication delay and, for each routine METAR, the
first S24 minute whose reading already rounded to that METAR's temperature and
when we saw it.

    python -I 37_singapore_live_lead.py log <minutes> <out.json>
    python -I 37_singapore_live_lead.py analyse <out.json>
"""
import json
import math
import re
import statistics as st
import sys
import time
from datetime import datetime, timezone

import httpx


def log(minutes, out):
    seen = {"s24": {}, "metar": {}}
    with httpx.Client(timeout=20, headers={"User-Agent": "Mozilla/5.0"}) as cl:
        end = time.time() + 60 * minutes
        while time.time() < end:
            now = time.time()
            try:
                d = cl.get("https://api-open.data.gov.sg/v2/real-time/api/air-temperature").json()["data"]
                for rd in d["readings"]:
                    t = int(datetime.fromisoformat(rd["timestamp"]).timestamp())
                    for x in rd["data"]:
                        if x["stationId"] == "S24":
                            seen["s24"].setdefault(str(t), [now, x["value"]])
            except Exception:
                pass
            try:
                for x in cl.get("https://aviationweather.gov/api/data/metar",
                                params={"ids": "WSSS", "format": "json", "hours": 2}).json():
                    seen["metar"].setdefault(str(x["obsTime"]), [now, x.get("rawOb"), x.get("receiptTime")])
            except Exception:
                pass
            json.dump(seen, open(out, "w"))
            time.sleep(30)


def analyse(path):
    seen = json.load(open(path))
    start = min(v[0] for v in seen["s24"].values())
    delays = [v[0] - int(t) for t, v in seen["s24"].items() if v[0] - start > 60]
    print(f"S24 minutes seen: {len(delays)}; publication delay median {st.median(delays) / 60:.1f} min, "
          f"90th pct {sorted(delays)[int(0.9 * len(delays))] / 60:.1f} min")
    s24 = sorted((int(t), v[0], v[1]) for t, v in seen["s24"].items())
    for ot, (first, raw, rcpt) in sorted((int(k), v) for k, v in seen["metar"].items()):
        if first - start < 60 or not raw or raw.startswith("SPECI"):
            continue
        m = re.search(r"\s(M?\d{2})/", " " + raw)
        c = int(m.group(1).replace("M", "-")) if m else None
        prev = [x for x in s24 if ot - 1800 < x[0] <= ot]
        hit = next((x for x in prev if math.floor(x[2] + 0.5) == c), None)
        print(f"  METAR {datetime.fromtimestamp(ot, timezone.utc):%H:%M} {c}°C seen +{(first - ot) / 60:.1f} min; "
              + (f"S24 first at {c}°C: {datetime.fromtimestamp(hit[0], timezone.utc):%H:%M}, seen "
                 f"{(first - hit[1]) / 60:.1f} min before the METAR" if hit else "S24 never at that value in the 30 min before"))


if __name__ == "__main__":
    if sys.argv[1] == "log":
        log(int(sys.argv[2]), sys.argv[3])
    else:
        analyse(sys.argv[2])
