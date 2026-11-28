# Adama (אדמה) — geography and terrain

Agent definition: [`.claude/agents/adama.md`](../../../../.claude/agents/adama.md).
Geography, terrain and local winds around each settlement station. No probability,
money or betting.

## Files

| File | What | Measured? |
|---|---|---|
| `build_station_data.py` | Rebuilds `stations.json` and `stations.md` (docstring says how) | — |
| `stations.json` | Every city's settlement station and neighbours: position, elevation, distance to open sea, neighbour Δ-elevation, Δ-sea, lift | **measured** |
| `stations.md` | The same, readable | **measured** |
| `terrain-notes.md` | Per-station setting and local effects (sea breeze, foehn, marine layer, inversions…) | general knowledge, **not measured** |

The settlement station for each city comes from the resolution rules of
Polymarket's November 2026 markets (Gamma event descriptions, 2–26 Nov): 48
airports via `aviationweather.gov`, plus Hong Kong, which settles on the Hong Kong
Observatory headquarters. If Polymarket changes a station, update `SETTLEMENT` in
`build_station_data.py` and rerun it.

## Open questions (found while building this folder, 2026-11-28)

0. **Answered and fixed 28.11 (R-2026-11-28e, migration 036):** the live rows read London EGLL and Houston
   KIAH (owner's screenshot), Denver KDEN (correct). The start-up seed resets
   London, New York, Houston and Dallas to non-rules stations on every deploy.
1. **London and Denver: the bot may be reading the wrong station.** The rules
   settle London on **EGLC** (London City) and Denver on **KDEN** (all 24 events
   each, 2–26 Nov). The bot's neighbour table (`app/nearby/stations.py`, generated
   16 Nov from the live city rows) is keyed on **EGLL** and **KBKF**, and
   `app/utils/seed.py` seeds London as EGLL. RESEARCH.md §4 lists KBKF as the
   Denver rules' station in late October, so Denver's rule may have changed since
   then. **To verify:** the station audit on the admin screen shows what each live
   city row reads. If those rows still read EGLL / KBKF, they need fixing (admin →
   station audit → apply), and the neighbour table needs regenerating for both
   cities. Not changed here: this folder does not touch the bot.
2. **Hong Kong** settles on HKO HQ (Kowloon, urban, 32 m). The bot reads VHHH,
   25.9 km W on a sea-surrounded island (known, RESEARCH §1 item 9).
3. **SPECI reports do not count for settlement** (November rules: routine METARs
   only, T-group tenths). The bot counts every report. See RESEARCH.md
   R-2026-11-28b.

## Ideas this folder makes possible (not done)

- Does a neighbour's lift depend on geography — same elevation and same distance
  to the sea vs not? (A question for Mr. Mispar, using `stations.json`.)
- Which stations' highs are driven by a local wind regime (sea breeze, foehn,
  Santa Ana, berg wind, cold-air damming)? Those are the days a regional forecast
  misses. A wind-direction filter could be measured on METARs.
