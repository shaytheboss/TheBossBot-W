"""The Referee's rules check — have the settlement rules changed?

Reads the resolution text of every open daily highest-temperature event on
Polymarket (Gamma, public), extracts what decides each city — the source, the
station, the unit, whether SPECI counts, the rounding rule — and compares it
with the last accepted snapshot (`rules-snapshot.json` next to this file).

    python -I weather-arb-bot/docs/team/referee/check_rules.py            # report only
    python -I weather-arb-bot/docs/team/referee/check_rules.py --update   # accept as the new snapshot

Writes `reports/<date>-rules.md`. Exit code 0 = no change, 1 = something changed
(a station, a source, the wording of the rule, a city added or gone), 2 = could
not read Gamma. Needs only `httpx`. Takes ~20 seconds.

The rule's WORDING is compared as a template: the city, station, dates and
numbers are replaced by placeholders and the rest is hashed, so a changed
sentence anywhere in the rules shows up even if nobody thought to look for it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT = os.path.join(HERE, "rules-snapshot.json")
GAMMA = "https://gamma-api.polymarket.com/events"
PREFIX = "highest-temperature-in-"


def fetch_open_events() -> list[dict]:
    out, offset = [], 0
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"}, timeout=40) as cl:
        while offset < 3000:
            r = cl.get(GAMMA, params={"tag_slug": "weather", "closed": "false", "limit": 50, "offset": offset})
            r.raise_for_status()
            page = r.json()
            if not page:
                break
            out += [e for e in page if isinstance(e, dict) and (e.get("slug") or "").startswith(PREFIX)]
            offset += 50
    return out


def city_of(slug: str) -> str:
    return re.sub(r"^highest-temperature-in-(.*)-on-.*$", r"\1", slug)


def extract(desc: str) -> dict:
    d = desc or ""
    station = (re.search(r"[?&]ids=([A-Z0-9]{4})", d) or re.search(r"site=([A-Z0-9]{4})", d)
               or re.search(r"wunderground\.com/[^\s\"]*?/([A-Z]{4})\b", d))
    if "weather.gov.hk" in d or "Hong Kong Observatory" in d:
        source, station_code = "HKO", "HKO"
    elif "aviationweather.gov" in d:
        source, station_code = "aviationweather METAR", station.group(1) if station else None
    elif "weather.gov" in d:
        source, station_code = "weather.gov timeseries", station.group(1) if station else None
    elif "wunderground" in d.lower():
        source, station_code = "Wunderground", station.group(1) if station else None
    else:
        source, station_code = "unknown", station.group(1) if station else None
    unit = "F" if "whole degrees Fahrenheit" in d else "C" if "whole degrees Celsius" in d else "?"
    return {
        "source": source,
        "station": station_code,
        "unit": unit,
        "speci_excluded": bool(re.search(r"SPECI[^.]*does not count", d)),
        "tenths_t_group": "tenths of a degree Celsius" in d,
        "half_up": "exactly half rounded up" in d,
        "template": template_hash(d, station_code),
    }


def template_hash(desc: str, station: str | None) -> str:
    t = desc
    if station:
        t = t.replace(station, "<STN>")
    t = re.sub(r"https?://\S+", "<URL>", t)
    t = re.sub(r"\b\d+(\.\d+)?\b", "<N>", t)
    t = re.sub(r"\b(January|February|March|April|May|June|July|August|September|October|November|December|"
               r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b", "<MON>", t)
    # the station's name wherever it precedes its code: "at Denver International Airport (KDEN)"
    t = re.sub(r"\b(at|for) [^()\n]{2,90}? \(<STN>\)", r"\1 <SITE> (<STN>)", t)
    t = re.sub(r"\s+", " ", t).strip()
    return hashlib.sha256(t.encode()).hexdigest()[:12]


def summarise(events: list[dict]) -> dict:
    by_city: dict = defaultdict(list)
    for e in events:
        by_city[city_of(e["slug"])].append(extract(e.get("description") or ""))
    out = {}
    for city, rows in sorted(by_city.items()):
        # the most common reading across the city's open events; disagreement is reported
        key = Counter(json.dumps(r, sort_keys=True) for r in rows).most_common()
        out[city] = json.loads(key[0][0])
        if len(key) > 1:
            out[city]["_variants"] = len(key)
    return out


def compare(old: dict, new: dict) -> list[str]:
    notes = []
    for city in sorted(set(old) | set(new)):
        if city not in new:
            notes.append(f"- **{city}**: no open event now (was in the snapshot)")
            continue
        if city not in old:
            notes.append(f"- **{city}**: NEW city — {new[city]['station']} via {new[city]['source']}, °{new[city]['unit']}")
            continue
        for k in ("source", "station", "unit", "speci_excluded", "tenths_t_group", "half_up", "template"):
            if old[city].get(k) != new[city].get(k):
                notes.append(f"- **{city}**: {k} {old[city].get(k)!r} → {new[city].get(k)!r}")
        if new[city].get("_variants"):
            notes.append(f"- **{city}**: its open events disagree ({new[city]['_variants']} variants)")
    return notes


def main() -> int:
    update = "--update" in sys.argv
    try:
        events = fetch_open_events()
    except Exception as e:  # noqa: BLE001
        print(f"could not read Gamma: {e}")
        return 2
    new = summarise(events)
    old = json.load(open(SNAPSHOT)) if os.path.exists(SNAPSHOT) else {}
    notes = compare(old, new) if old else ["- no snapshot yet — this run becomes the baseline (`--update`)"]
    templates = Counter(v["template"] for v in new.values())
    today = datetime.now(timezone.utc).date().isoformat()
    lines = [f"# Rules check — {today}", "",
             f"{len(events)} open temperature events, {len(new)} cities, "
             f"{len(templates)} rule template(s): " + ", ".join(f"`{t}` ×{n}" for t, n in templates.most_common()),
             "", "## Changes since the snapshot", ""] + (notes or ["- none"]) + [
             "", "## Per city", "", "| City | Station | Source | Unit | SPECI excluded | Template |", "|---|---|---|---|---|---|"]
    lines += [f"| {c} | {v['station']} | {v['source']} | °{v['unit']} | {v['speci_excluded']} | `{v['template']}` |"
              for c, v in new.items()]
    os.makedirs(os.path.join(HERE, "reports"), exist_ok=True)
    path = os.path.join(HERE, "reports", f"{today}-rules.md")
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    changed = bool(old) and bool(notes)
    if update or not old:
        json.dump(new, open(SNAPSHOT, "w"), indent=1, sort_keys=True)
    print(f"{path}: {len(new)} cities, {'CHANGES: ' + str(len(notes)) if changed else 'no change'}")
    for n in notes[:20]:
        print(n)
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
