"""Madrid, by hand: AEMET's official hourly reading at Madrid-Barajas (LEMD) next to the
Polymarket buckets, like 58_tokyo_watch.py for Tokyo. AEMET only (owner, 22.12).

Why AEMET: a European METAR carries no T-group, so LEMD's METAR shows whole °C only. AEMET's
OpenData API publishes the hourly observation of station 3129 (MADRID AEROPUERTO) in tenths:
`ta` (the reading at the hour), `tamax` / `tamin` (the highest / lowest in the hour before it).
The public web page refreshes slowly; the API can be asked every minute, so `live` sees the new
hour as soon as AEMET writes it and prints how late that was.

Columns: temp = `ta` at the hour (°C); rnd = what a METAR would show at that minute (half up);
hr max = `tamax` of the hour; day max = the highest `tamax` so far today, rounded; hour max =
the highest rounded `ta` at :00 (what the :00 METARs have shown; the :30 METARs are not in
AEMET's hourly file). A bucket marked "dead?" is passed by `tamax` but not by an hourly
reading: the METAR reports a single minute, so a short peak between reports may never appear
in one (cf. Tokyo, R-2026-12-20a: 4 of 17 such buckets were not killed by a later report).
Madrid settles on LEMD's routine METARs (RESEARCH.md §1 item 9), not on AEMET.

Needs a free AEMET key (https://opendata.aemet.es/centrodedescargas/altaUsuario), in the
environment as AEMET_API_KEY. It is sent as a header, never printed. Standard library only:

    export AEMET_API_KEY=...                    # Windows: set AEMET_API_KEY=...
    python3 59_madrid_aemet_watch.py live       # waits for each new hourly reading, prints it with the book
    python3 59_madrid_aemet_watch.py today      # the last 24 h AEMET keeps, with the nearby buckets'
                                                # YES price at the hour and one hour later

`live` asks every 60 s from the hour until the new reading is in, then waits for the next hour
(about 2 requests a minute while waiting; AEMET answers 429 if asked too often, and the script
then backs off).

Not tested against the live API from the session that wrote it (opendata.aemet.es is not
reachable there); the parsing was tested on a payload in AEMET's documented format. Not a
trading signal.
"""
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

MAD = ZoneInfo("Europe/Madrid")
AEMET = "https://opendata.aemet.es/opendata/api"
STATION = "3129"                         # MADRID AEROPUERTO (Barajas), LEMD
EVERY = 60                               # seconds between asks while waiting for the new hour


class AemetError(Exception):
    pass


def get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "madrid-watch", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:            # AEMET serves some files as ISO-8859-15
        return raw.decode("latin-1")


def key():
    k = os.environ.get("AEMET_API_KEY", "").strip()
    if not k:
        sys.exit("Set AEMET_API_KEY first (free key: https://opendata.aemet.es/centrodedescargas/altaUsuario).")
    return k


def aemet_rows():
    """The last ~24 h of hourly observations of station 3129, as AEMET returns them.

    AEMET answers in two steps: the API call returns {"estado", "descripcion", "datos": <url>},
    and the data are at that url (valid for a few minutes)."""
    try:
        meta = json.loads(get(f"{AEMET}/observacion/convencional/datos/estacion/{STATION}", {"api_key": key()}))
    except urllib.error.HTTPError as e:
        raise AemetError(f"HTTP {e.code}") from None
    if meta.get("estado") != 200 or not meta.get("datos"):
        raise AemetError(f"estado {meta.get('estado')}: {meta.get('descripcion')}")
    return json.loads(get(meta["datos"]))


def parse(rows):
    """{datetime UTC of the hour: (ta, tamax, tamin)}, oldest first. `fint` is UTC."""
    out = {}
    for r in rows:
        if str(r.get("idema")) != STATION or r.get("ta") is None:
            continue
        t = datetime.fromisoformat(r["fint"].replace("Z", "")[:19]).replace(tzinfo=timezone.utc)
        out[t] = (float(r["ta"]), None if r.get("tamax") is None else float(r["tamax"]),
                  None if r.get("tamin") is None else float(r["tamin"]))
    return dict(sorted(out.items()))


def rnd(x):
    return math.floor(x + 0.5)


def table(obs, day):
    """Rows of (time UTC, ta, rounded, tamax, day max, hour max) for one Madrid local day.

    The hour ending at local midnight (00:00) belongs to the day before; its `tamax` covers
    23:00–24:00 of that day."""
    rows, dmax, hmax = [], None, None
    for t, (ta, tx, _) in obs.items():
        loc = t.astimezone(MAD)
        if (loc - timedelta(minutes=1)).date() != day:
            continue
        top = rnd(max(ta, tx) if tx is not None else ta)        # tamax should be >= ta; guard anyway
        dmax = top if dmax is None else max(dmax, top)
        if loc.date() == day:            # the 00:00 reading itself is the next day's first minute
            hmax = rnd(ta) if hmax is None else max(hmax, rnd(ta))
        rows.append((t, ta, rnd(ta), tx, dmax, hmax))
    return rows


def buckets(day):
    """The Madrid buckets of `day` from gamma: [(label, lo, hi, yes token, best bid, best ask)]."""
    slug = f"highest-temperature-in-madrid-on-{day:%B}-{day.day}-{day.year}".lower()
    ev = json.loads(get(f"https://gamma-api.polymarket.com/events?slug={slug}"))
    out = []
    for m in (ev[0]["markets"] if ev else []):
        lab = m.get("groupItemTitle") or ""
        n = int(re.search(r"-?\d+", lab).group())
        lo, hi = (None, n) if "below" in lab else (n, None) if "higher" in lab else (n, n)
        toks = json.loads(m["clobTokenIds"])
        yi = [o.lower() for o in json.loads(m["outcomes"])].index("yes")
        out.append((lab, lo, hi, toks[yi], m.get("bestBid"), m.get("bestAsk")))
    return sorted(out, key=lambda b: (b[1] if b[1] is not None else -99))


def status(b, day_max, hour_max):
    lo, hi = b[1], b[2]
    if hi is not None and hour_max is not None and hour_max > hi:
        return "dead (hourly reading)"
    if hi is not None and day_max is not None and day_max > hi:
        return "dead? (hour max only)"
    if day_max is not None and (lo is None or day_max >= lo) and (hi is None or day_max <= hi):
        return "<- day max is here"
    return ""


def show(obs, seen=None):
    now = datetime.now(MAD)
    rows = table(obs, now.date())
    if not rows:
        print(f"\n{now:%H:%M:%S} Madrid  no AEMET reading for today yet")
        return
    t, ta, r, tx, dmax, hmax = rows[-1]
    when = "already out when started"
    if seen:
        when = f"seen {seen.astimezone(MAD):%H:%M:%S} (+{(seen - t).total_seconds() / 60:.1f} min after the hour)"
    print(f"\n{now:%H:%M:%S} Madrid  AEMET {t.astimezone(MAD):%H:%M}: {ta:.1f} °C → {r}   "
          f"hour max {'—' if tx is None else f'{tx:.1f}'}   day max {dmax}   hourly max {hmax}   [{when}]")
    top = max(ta, tx) if tx is not None else ta
    print(f"   to the next rounding: the hour max {top:.1f} needs +{math.floor(top + 0.5) + 0.5 - top:.1f} °C "
          f"to show {rnd(top) + 1} in a METAR")
    try:
        for b in buckets(now.date()):
            print(f"   {b[0]:>16}  YES bid {b[4]!s:>5}  ask {b[5]!s:>5}   {status(b, dmax, hmax)}")
    except Exception as e:
        print("   Polymarket:", e)


def live():
    print("waiting for AEMET's next hourly reading at Madrid-Barajas (Ctrl+C to stop) ...")
    print(f"{datetime.now(MAD):%H:%M:%S} Madrid  asking AEMET for the last 24 h ...")
    obs, wait = {}, EVERY
    try:
        obs = parse(aemet_rows())
        show(obs)
    except (AemetError, OSError, ValueError) as e:
        print("AEMET:", e)
    while True:
        now = datetime.now(timezone.utc)
        due = now.replace(minute=0, second=0, microsecond=0)        # the hour we are waiting for
        if obs and max(obs) >= due:                                 # already have it: sleep to the next hour
            nxt = due + timedelta(hours=1)
            print(f"{datetime.now(MAD):%H:%M:%S} have the {due.astimezone(MAD):%H:%M} reading; "
                  f"sleeping until {nxt.astimezone(MAD):%H:%M}, then asking every {EVERY} s")
            time.sleep(max(5, (nxt - now).total_seconds()))
            continue
        try:
            new = parse(aemet_rows())
            wait = EVERY
        except AemetError as e:
            print(f"{datetime.now(MAD):%H:%M:%S} AEMET: {e}")
            wait = min(600, wait * 2) if "429" in str(e) else EVERY
            time.sleep(wait)
            continue
        except (OSError, ValueError) as e:
            print(f"{datetime.now(MAD):%H:%M:%S} AEMET: {e}")
            time.sleep(EVERY)
            continue
        if new and (not obs or max(new) > max(obs)):
            obs = {**obs, **new}
            show(obs, datetime.now(timezone.utc))
        else:
            newest = f"{max(new).astimezone(MAD):%H:%M}" if new else "none"
            print(f"{datetime.now(MAD):%H:%M:%S} asked AEMET: the {due.astimezone(MAD):%H:%M} reading is not out yet "
                  f"(newest {newest}); asking again in {wait} s")
        time.sleep(wait)


def prices(token, t0, t1):
    """Minute prices from data-api v2/prices-history."""
    try:
        j = json.loads(get(f"https://data-api.polymarket.com/v2/prices-history?token_id={token}"
                           f"&start={int(t0)}&end={int(t1)}&bucket_seconds=60&limit=1000"))
    except Exception:
        return []
    return sorted((x["timestamp"], x["price"]) for x in j.get("data", []) if x.get("resolution_seconds") != 0)


def near(hist, ts):
    later = [p for t, p in hist if t >= ts]
    return f"{later[0]:.2f}" if later else "  — "


def today():
    obs = parse(aemet_rows())
    day = datetime.now(MAD).date()
    rows = table(obs, day)
    if not rows:
        print("AEMET has no reading for today yet.")
        return
    bs = buckets(day)
    t0 = rows[0][0].timestamp()
    hist = {b[0]: prices(b[3], t0, t0 + 26 * 3600) for b in bs}
    print(f"Madrid-Barajas (AEMET {STATION}) {day}: local  temp  rnd  hr max  day max  hourly max | "
          f"YES of the nearby buckets at the hour / one hour later")
    prev = None
    for t, ta, r, tx, dmax, hmax in rows:
        mark = "  NEW HIGH" if prev is not None and dmax > prev else ""
        prev = dmax
        nb = [b for b in bs if (b[2] if b[2] is not None else 99) >= dmax - 1
              and (b[1] if b[1] is not None else -99) <= dmax + 1]
        px = "  ".join(f"{b[0]}: {near(hist[b[0]], t.timestamp())}/{near(hist[b[0]], t.timestamp() + 3600)}"
                       for b in nb)
        print(f"  {t.astimezone(MAD):%H:%M} {ta:5.1f}  {r:3}  {'—' if tx is None else f'{tx:.1f}':>6}  {dmax:6}  "
              f"{hmax if hmax is not None else '—':>6}{mark:10} | {px}")


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    if len(sys.argv) > 1 and sys.argv[1] == "today":
        today()
    else:
        live()
