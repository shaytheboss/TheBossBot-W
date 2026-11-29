# The Forecaster (החזאי) — models, regimes, timing

Agent definition: [`.claude/agents/forecaster.md`](../../../../.claude/agents/forecaster.md).
Adama owns *where* (the site); the Forecaster owns *when* and *what weather*.

## Measured here

- **ECMWF release timing, from the market:** the most profitable wallet buys in
  ~1-minute bursts starting **07:20, 13:30, 19:40 and 01:20 UTC**, 20–40 minutes
  after each ECMWF run is published, almost always for the next day
  (R-2026-11-27g). The market moves at those times.
- **The bot's model vs the market:** no information beyond the price (2,260
  settled trades; RESEARCH §1 item 3). Its stated confidence is inflated (§1
  item 4).
- **The daily peak:** intraday entries before a city's usual peak hour won 65%
  vs 78% after (z = 3.0, n = 500; §1 item 11). The bot records each city's
  daily peak hour (`daily_peaks`, the peak guard).
- **A dead bucket is priced out within minutes of the METAR** (R-2026-11-29a):
  the market reads the observations as fast as anyone.

## General knowledge (not measured here — verify before relying on it)

| Model | Runs (UTC) | Typically available | Notes |
|---|---|---|---|
| ECMWF IFS (HRES) | 00, 06, 12, 18 | ~6–8 h after the run | the reference global model; 06/18 shorter range |
| ECMWF ENS | 00, 12 (+06, 18) | ~7–9 h | 51 members — the spread is the uncertainty |
| GFS | 00, 06, 12, 18 | ~3.5–5 h | GEFS ensemble, 31 members |
| ICON (DWD) | 00, 06, 12, 18 | ~3–4 h | |
| HRRR (US) | hourly | ~1–1.5 h | 3 km, 18 h (48 h at 00/06/12/18) — best for US same-day |
| NBM / MOS (US) | hourly / 4× daily | — | statistical station max-temperature guidance |

Where models fail on the daily high (with the stations it bites — see Adama's
`terrain-notes.md`): marine layer and sea breeze (KLAX, KSFO, coastal Asia);
cold-air damming (KATL); fronts timed an hour or two wrong (US Midwest/South);
convection and cloud breaking at peak time (KHOU, KMIA, MMMX); winter
inversions and fog (LIMC, EDDM, VILK, ZBAA); foehn / chinook / Santa Ana / berg
winds (EDDM, KDEN, KLAX, FACT); a warm night before a cold front, when the day's
high is at midnight (UK and northern Europe in winter).

## Questions to work on

- Does the ECMWF release move the price toward the eventual bucket (information)
  or away (noise)? The wallet data says it pays to be first; how much is left
  five minutes later is the Trader's question.
- Which cities' highs are most often set by a short spike between routine
  reports (the SPECI cases) — Adama measured where SPECIs are frequent.
