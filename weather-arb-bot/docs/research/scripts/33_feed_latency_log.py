"""Which free feed shows a new METAR first: IEM or aviationweather? (R-2026-11-29i)

IEM (mesonet.agron.iastate.edu, fed from NOAAport) was the only other free METAR
feed reachable from the cloud sessions. This logger polls both every 30 s and
records the first time each (station, observation) appears in each feed, plus
aviationweather's own `receiptTime`; `analyse` prints the delays after the
observation time. Run it for ≥ 2 h so every station has two full report cycles;
reports already up when the log starts are marked and should be ignored.

    python -I 33_feed_latency_log.py log <minutes> <out.json>
    python -I 33_feed_latency_log.py analyse <out.json>

29 Nov 2026, 13:06–15:06 UTC, 12 stations: IEM was never ahead of aviationweather
(0–3 min behind); aviationweather shows a report within ~30 s of its receipt.
The delay is upstream — receipt 2.5–3.8 min after the observation in the US, ~5
London and Ankara, 5–9 Tokyo, ~7 Toronto, ~8 Kuala Lumpur, 13–15 Mexico City.
"""
import json
import sys
import time
from datetime import datetime, timezone

import httpx

IEM = {"KORD": ("ORD", "IL_ASOS"), "KLGA": ("LGA", "NY_ASOS"), "KDAL": ("DAL", "TX_ASOS"), "KATL": ("ATL", "GA_ASOS"),
       "KDEN": ("DEN", "CO_ASOS"), "KMIA": ("MIA", "FL_ASOS"), "MMMX": ("MMMX", "MX__ASOS"), "LTAC": ("LTAC", "TR__ASOS"),
       "RJTT": ("RJTT", "JP__ASOS"), "CYYZ": ("CYYZ", "CA_ON_ASOS"), "EGLC": ("EGLC", "GB__ASOS"), "WMKK": ("WMKK", "MY__ASOS")}


def log(minutes, out):
    seen = {}
    with httpx.Client(timeout=20, headers={"User-Agent": "Mozilla/5.0"}) as cl:
        end = time.time() + 60 * minutes
        while time.time() < end:
            for icao, (sid, net) in IEM.items():
                try:
                    d = cl.get("https://mesonet.agron.iastate.edu/api/1/currents.json",
                               params={"station": sid, "network": net}).json()["data"]
                    if d:
                        seen.setdefault(("iem", icao, d[0]["utc_valid"]),
                                        (datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                         (d[0].get("raw") or "")[:40]))
                except Exception:
                    pass
            try:
                for x in cl.get("https://aviationweather.gov/api/data/metar",
                                params={"ids": ",".join(IEM), "format": "json", "hours": 1}).json():
                    k = ("avwx", x["icaoId"], datetime.fromtimestamp(x["obsTime"], timezone.utc).strftime("%Y-%m-%dT%H:%M:00Z"))
                    seen.setdefault(k, (datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                        x.get("receiptTime"), x.get("metarType")))
            except Exception:
                pass
            json.dump([list(k) + list(v) for k, v in seen.items()], open(out, "w"))
            time.sleep(30)


def _t(s):
    s = s.replace(" ", "T").replace("Z", "")
    if "+" in s[10:]:
        s = s[:s.index("+", 10)]
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def analyse(path):
    iem, av = {}, {}
    rows = json.load(open(path))
    for r in rows:
        (iem if r[0] == "iem" else av)[(r[1], r[2][:16])] = r[3:]
    start = min(_t(r[3]) for r in rows)
    print("station obs   type    IEM  avwx-seen  avwx-receipt   (minutes after the observation)")
    for k in sorted(set(iem) | set(av)):
        i, a, obs = iem.get(k), av.get(k), _t(k[1])
        first = min(_t(x[0]) for x in (i, a) if x)

        def lag(s):
            return f"{(_t(s) - obs).total_seconds() / 60:5.1f}" if s else "    -"
        note = "  (already up at start)" if (first - start).total_seconds() < 40 else ""
        print(f"{k[0]} {k[1][11:]} {(a[2] if a else '?'):6} {lag(i[0] if i else None)} "
              f"{lag(a[0] if a else None)} {lag(a[1] if a else None)}{note}")


if __name__ == "__main__":
    if sys.argv[1] == "log":
        log(int(sys.argv[2]), sys.argv[3])
    else:
        analyse(sys.argv[2])
