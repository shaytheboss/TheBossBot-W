"""Tokyo, by hand: JMA's AMeDAS Haneda readings next to the Polymarket buckets (R-2026-12-20a/b).

RJTT's METAR — what Tokyo settles on — is the AMeDAS Haneda reading at :00 and :30, rounded half
up (R-2026-12-20a). The readings at :10/:20/:40/:50 are the same sensor between reports. JMA
writes each slot ~5.5–7 min after its time, and its CDN (CloudFront, `max-age=60`) may serve the
old copy for up to another minute: that is the gap you see between a reading and its line.
`live` checks Haneda's file every 5 s, so it adds only a few seconds more. Standard library
only, so it runs on any computer with Python 3:

    python3 58_tokyo_watch.py live              # waits for each new reading, prints it with the book
    python3 58_tokyo_watch.py day 2026-12-19    # one past day (JMA keeps ~10 days): every reading,
                                                # and each nearby bucket's YES price 1 and 10 min
                                                # after the reading was published

Columns: temp = the reading (°C); rnd = what a METAR would show at that minute; day max = the
highest reading so far (rounded); report max = the highest :00/:30 reading (what the METARs have
shown). A bucket marked "dead?" is passed by a reading but not yet by a report — R-2026-12-20a:
4 of 17 such buckets in November were NOT killed by a later report.

Not a trading signal. Every rule tried on it lost after costs (R-2026-12-20a, b).
"""
import email.utils
import json
import math
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
AMEDAS = "https://www.jma.go.jp/bosai/amedas/data"
HANEDA = "44166"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "tokyo-watch"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def rnd(x):
    return math.floor(x + 0.5)


def readings(day):
    """{datetime JST: temp} for one JST day, from JMA's 3-hour point files."""
    out = {}
    for hh in range(0, 24, 3):
        try:
            j = json.loads(get(f"{AMEDAS}/point/{HANEDA}/{day:%Y%m%d}_{hh:02d}.json"))
        except Exception:
            continue
        for k, v in j.items():
            t = datetime.strptime(k, "%Y%m%d%H%M%S").replace(tzinfo=JST)
            if t.date() == day and v.get("temp") and v["temp"][0] is not None:
                out[t] = v["temp"][0]
    return dict(sorted(out.items()))


def buckets(day):
    """Today's Tokyo buckets from gamma: [(label, lo, hi, yes token, best bid, best ask)]."""
    slug = f"highest-temperature-in-tokyo-on-{day:%B}-{day.day}-{day.year}".lower()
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


def status(b, day_max, rep_max):
    lo, hi = b[1], b[2]
    if hi is not None and rep_max is not None and rep_max > hi:
        return "dead (report)"
    if hi is not None and day_max is not None and day_max > hi:
        return "dead? (reading only)"
    if (lo is None or day_max >= lo) and (hi is None or day_max <= hi):
        return "<- reading is here"
    return ""


def table(rs):
    """Rows of (time, temp, rounded, day max, report max)."""
    rows, dmax, rmax = [], None, None
    for t, v in rs.items():
        dmax = rnd(v) if dmax is None else max(dmax, rnd(v))
        if t.minute in (0, 30):
            rmax = rnd(v) if rmax is None else max(rmax, rnd(v))
        rows.append((t, v, rnd(v), dmax, rmax))
    return rows


def block_file(t, since):
    """The 3-hour point file holding slot t, fetched only if changed since `since` (If-Modified-Since).
    Returns (json or None, Last-Modified)."""
    url = f"{AMEDAS}/point/{HANEDA}/{t:%Y%m%d}_{t.hour // 3 * 3:02d}.json"
    hdr = {"User-Agent": "tokyo-watch"}
    if since:
        hdr["If-Modified-Since"] = since
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=15) as r:
            return json.loads(r.read().decode("utf-8")), r.headers.get("Last-Modified")
    except urllib.error.HTTPError as e:
        if e.code in (304, 404):  # unchanged, or the block's file does not exist yet
            return None, since
        raise


def show(rs, today, published=None):
    t, v, r, dmax, rmax = table(rs)[-1]
    kind = "REPORT minute" if t.minute in (0, 30) else "between reports"
    when = "already out when started"
    if published:
        p = email.utils.parsedate_to_datetime(published).astimezone(JST)
        when = f"JMA wrote it {p:%H:%M:%S} (+{(p - t).total_seconds() / 60:.1f} min)"
    print(f"\n{datetime.now(JST):%H:%M:%S} JST  reading {t:%H:%M} ({kind}): {v:.1f} °C → {r}   "
          f"day max {dmax}   report max {rmax}   [{when}]")
    try:
        for b in buckets(today):
            print(f"   {b[0]:>16}  YES bid {b[4]!s:>5}  ask {b[5]!s:>5}   {status(b, dmax, rmax)}")
    except Exception as e:
        print("   Polymarket:", e)


def live(every=5):
    """Checks Haneda's own file every `every` s with If-Modified-Since (a 304 when nothing changed).
    JMA writes that file ~10–15 s before it updates latest_time.txt (seen 21.12)."""
    today = datetime.now(JST).date()
    rs = readings(today)
    print("waiting for JMA's next 10-minute slot (Ctrl+C to stop) ...")
    if rs:
        show(rs, today)
    last = max(rs) if rs else None
    since = {}
    while True:
        now = datetime.now(JST)
        if now.date() != today:
            today, rs = now.date(), {}
        nxt = last + timedelta(minutes=10) if last else now.replace(minute=now.minute // 10 * 10, second=0,
                                                                    microsecond=0)
        if now - nxt > timedelta(minutes=25):  # JMA skipped a slot: move on
            last = nxt
            continue
        key = f"{nxt:%Y%m%d}_{nxt.hour // 3}"
        try:
            j, lm = block_file(nxt, since.get(key))
        except Exception as e:
            print("JMA:", e)
            time.sleep(every)
            continue
        since[key] = lm
        if j:
            for k, v in j.items():
                t = datetime.strptime(k, "%Y%m%d%H%M%S").replace(tzinfo=JST)
                if t.date() == today and v.get("temp") and v["temp"][0] is not None:
                    rs[t] = v["temp"][0]
            rs = dict(sorted(rs.items()))
            if rs and (last is None or max(rs) > last):
                last = max(rs)
                show(rs, today, lm)
        time.sleep(every)


def price_at(token, t0, t1):
    """Minute prices from data-api v2/prices-history (CLOB's /prices-history was retired in 12.2026)."""
    out, cursor = [], ""
    for _ in range(5):
        try:
            j = json.loads(get(f"https://data-api.polymarket.com/v2/prices-history?token_id={token}"
                               f"&start={int(t0)}&end={int(t1)}&bucket_seconds=60&limit=1000"
                               + (f"&cursor={cursor}" if cursor else "")))
        except Exception:
            break
        out += [(x["timestamp"], x["price"]) for x in j.get("data", [])]
        cursor = j.get("next_cursor") or ""
        if not cursor:
            break
    return sorted(out)


def near(hist, ts):
    later = [p for t, p in hist if t >= ts]
    return f"{later[0]:.2f}" if later else "  — "


def day_view(d):
    day = date.fromisoformat(d)
    rows = table(readings(day))
    if not rows:
        print("JMA has no readings for that day (it keeps ~10 days).")
        return
    bs = buckets(day)
    t0 = rows[0][0].timestamp()
    hist = {b[0]: price_at(b[3], t0, t0 + 86400) for b in bs}
    print(f"Haneda {d}: time  temp  rnd  day max  report max | YES of the nearby buckets 1 / 10 min after "
          f"publication (+6.8 min)")
    prev = None
    for t, v, r, dmax, rmax in rows:
        if t.hour < 6 or t.hour > 18:
            continue
        mark = "  NEW HIGH" if prev is not None and dmax > prev else ""
        prev = dmax
        pub = t.timestamp() + 6.8 * 60
        nb = [b for b in bs if (b[2] if b[2] is not None else 99) >= dmax - 1
              and (b[1] if b[1] is not None else -99) <= dmax + 1]
        px = "  ".join(f"{b[0]}: {near(hist[b[0]], pub + 60)}/{near(hist[b[0]], pub + 600)}" for b in nb)
        rep = "R" if t.minute in (0, 30) else " "
        print(f"  {t:%H:%M}{rep} {v:5.1f}  {r:3}  {dmax:6}  {rmax if rmax is not None else '—':>6}{mark:10} | {px}")


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    if len(sys.argv) > 1 and sys.argv[1] == "day":
        day_view(sys.argv[2])
    else:
        live()
