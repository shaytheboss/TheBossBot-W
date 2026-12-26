# Research scripts

Offline analyses behind the entries in [`../../RESEARCH.md`](../../RESEARCH.md).
They are not part of the bot: nothing in `app/` imports them, they are not linted
or tested, and they cost nothing on Railway. Each file's docstring says what it
answers and how to run it.

Run them with a Python that has `pandas`, `numpy` and `httpx` (the bot's
`requirements.txt` plus `pandas`), and with `-I` when they read downloaded files.

## The data folder (`<DATA>`)

Most scripts take one argument, a working folder laid out like this:

| Path | What | How to get it |
|---|---|---|
| `<DATA>/shadow_in/shadow.csv` | Hourly model-vs-market snapshot of every bucket (`model_p`, `market_p`, `bid`, `ask`, `forecast_high_f`, `v2_p`, `won`, …) | Dashboard → Stats → set the from-date → **⬇ Shadow study (ZIP, small)**, unzip. Kept 45 days. |
| `<DATA>/gamma/closed_*.json` | Closed weather events with their buckets, token ids and settled prices | `00_fetch_gamma_closed_events.py` |
| `<DATA>/gamma/ht_open.json` | Open temperature events (only for `14_`) | Gamma `/events?tag_slug=weather&closed=false` (gzip), keep `highest-temperature-*` |
| `<DATA>/ph/ph_series.npz`, `ph_meta.json` | 1-minute YES price per bucket over the city's event day | `04_fetch_minute_prices.py` |
| `real-track-*.csv` | The Real track table | Dashboard → Real track → **⬇ CSV** |
| `leaderboard.json`, `trades_nov.json` | Weather leaderboard and the leaders' trades | `08_` then `09_`, run in the same folder |

## Public endpoints and their quirks (checked 2026-11-27)

- **Gamma** `gamma-api.polymarket.com/events` — pages with `limit` > 50 are served
  only gzip-compressed (send `Accept-Encoding: gzip`, or curl `--compressed`).
- **CLOB** `clob.polymarket.com/prices-history?market=<token>&startTs&endTs&fidelity=1`
  — needs a `User-Agent` header. The price `p` is the **mid** (checked by `05_`).
- **Data API v1 and `lb-api` are retired (HTTP 410).** Use
  `data-api.polymarket.com/v2/…`: `trades?user=<wallet>&limit=1000` and
  `leaderboard?category=weather&time_period=day|week|month|all&limit=100`.
  Paging is cursor-only (`&cursor=<next_cursor>`); an `offset` parameter is an
  error. Trades carry no maker/taker flag: compare the price with the minute mid.
- **aviationweather.gov** METAR — a request for many stations and many hours is
  silently capped (~800 records); ask for ~8 stations per request.
- **IEM** `mesonet.agron.iastate.edu` — `api/1/currents.json?station=&network=`
  (latest METAR; never ahead of aviationweather), `cgi-bin/request/asos1min.py`
  (archived one-minute ASOS readings, whole °F, UTC; a month in one request is
  dropped by the server — ask for ~3 days), `cgi-bin/request/asos.py` with
  `report_type=1` (MADIS 5-minute readings, whole °C, ~40 min late on 29.11).
- **Open-Meteo single runs** `single-runs-api.open-meteo.com/v1/forecast?run=YYYY-MM-DDTHH:MM&forecast_hours=…&models=…`
  — one run exactly as issued (the plain forecast and historical-forecast APIs
  fill past hours from later runs: look-ahead). Works for `ecmwf_ifs025`,
  `ecmwf_aifs025_single`, `gfs_seamless`, `icon_seamless`, `jma_gsm`, `gem_global`,
  `meteofrance_arpege_world`, `ukmo_global_deterministic_10km`,
  `cma_grapes_global`; BOM is not served. GEM has no 06/18Z run, and the 400
  error names the model by an internal name (`cmc_gem_gdps_15km`). The
  previous-runs API worked on 30.11 too.
- Not reachable from the cloud sessions: Open-Meteo's historical-forecast API
  (refused 30.11), `docs.polymarket.com`, `deepmind.google`.

## Index

| Script | Question | RESEARCH.md |
|---|---|---|
| `01_realtrack_csv_breakdown.py` | Where does the live Real track win or lose? | R-2026-11-27a |
| `02_shadow_alpha_filter.py` | Does alpha's ≥91% add anything beyond a 70–85¢ price? | R-2026-11-27b |
| `03_shadow_far_buckets_and_hourly_jumps.py` | Far-from-forecast buckets; hourly jumps | R-2026-11-27d, e |
| `04`–`07` | Minute-level jumps: fetch, price check, fade/follow, robustness | R-2026-11-27f |
| `08`–`12` | What the profitable wallets do, and whether copying them pays | R-2026-11-27g |
| `13`, `14` | Replay the nearby-station signal on today's METARs and prices | R-2026-11-26a |
| `15_speci_vs_routine_max.py` | Does counting SPECI change the settled daily high? (Rules count routine METARs only.) No data folder; `[hours]` argument | R-2026-11-28b |
| `16_speci_settlement_check.py` | All of November: routine-only vs all reports against every settled bucket, and prices after real-time SPECI crossings. Fetches `<DATA>/metar_nov/` once | R-2026-11-28d |
| `32_receipt_trades_by_city.py` | Idea E's kill-test in all 48 cities: stale trades after aviationweather's receipt, by city and receipt delay | R-2026-11-29i |
| `33_feed_latency_log.py` | Live log: does IEM show a new METAR before aviationweather? (`log` / `analyse`) | R-2026-11-29i |
| `34_one_minute_sensor_vs_market.py` | The airport sensor's archived one-minute readings vs the market: does the price move when the sensor crosses a bucket's top, or only at the hourly report? Writes `<DATA>/sensor_crossings.json` | R-2026-11-29i |
| `34_review/` | Mr. Mispar's, the Challenger's and the manager's checks of `34_` (clustering, settlement scoring, delay curve, execution, clock shift) | R-2026-11-29i |
| `35_pre_report_repricing_by_city.py` | Per city: does a dead bucket's price wait for the report, or fall before it (someone already faster)? | R-2026-11-29i |
| `36_singapore_changi_sensor.py`, `37_singapore_live_lead.py` | Singapore's live one-minute Changi reading: match with the WSSS METAR, the script-34 test, and its live publication delay | R-2026-11-29j |
| `38_fetch_model_runs.py` | For every station and day, the freshest model run (7 global models) available at 10:00 and 11:00 local, exactly as issued (Open-Meteo single-runs API — no look-ahead). Writes `<DATA>/om_asof/` | R-2026-11-30a |
| `39_morning_model_error.py` | The owner's intraday idea: does each model's error against this morning's METARs tell today's max? Predictors P0–P3, error vs the settled max, calibration and trades against the minute mids, subgroups. Optional hours (`… 12,13`; after 11:00 the 11:00 runs are used) | R-2026-11-30a, c |
| `39_review/` | The Challenger's checks of `39_` (pre-check significance, fair single-model baseline, model-spread terciles) | R-2026-11-30a |
| `41_model_right_all_day.py` | Are the models that are right about the max also right through the day? Hour by hour: the closest model at each hour vs the furthest vs random, and the market's favourite | R-2026-11-30c |
| `42_fetch_history.py` | June–October routine METARs (IEM, checked: same daily max as aviationweather on 1,104/1,104 November city-days) and minute mids 09:00–14:00 local, for the per-city test | R-2026-12-01b |
| `43_per_city_morning_model.py` | The pre-registered per-city test (R-2026-12-01b): `prepare` merges June–October with November, `analyse` applies the fixed rule, cells, split and pass bars | R-2026-12-01b |
| `44_realtrack_start_hour.py` | Would the Real track do better starting at 06:00 local? `live` (the owner's CSV, by hour) and `replay` (the shadow study with the Real track's gates, buckets skipped at night re-qualifying later) | R-2026-12-01c |
| `45_morning_model_unplanned.py` | After `43_` failed: is the unplanned "summer, cities outside group A" line one city, one month or one cluster of dates? All four groups with t clustered by date; per city, leave-one-out, by month, the owner's frame | R-2026-12-02a |
| `46_realtrack_per_event.py` | Several Real track NOs on one city-day: at most one can lose; days by number of buys, buys by order within the day, "first buy only" / "at most two", and bot vs price vs outcome for "the max lands in one of them". `live` (the owner's CSV) and `replay` (shadow, from 08:00) | R-2026-12-02b |
| `47_realtrack_insights.py` | The Real track CSV cut by city, confidence, local hour, price, edge, spread, "regular bot held" and event date; a market-is-right simulation (per city-day) for how much of the city spread is luck; persistence between halves and against the shadow study's earlier dates | R-2026-12-04a |
| `48_sensor_gap_out_of_sample.py` | Out-of-sample run of `34_`'s sensor-crossing rule: `fetch` fills `34_`'s caches (US events from `00_`, aviationweather METARs, IEM one-minute readings) for new dates, `34_` runs unchanged, `report` scores the pre-registered bar (margin 1°F, +5 min mid, clustered by city-day), halves and per city | R-2026-12-10a |
| `49_aircraft_low_level_vs_asos.py` | Aircraft temperatures (NOAA MADIS, public archive ≥ 48 h old; WVSS-II real time) within 10–15 km of the 11 US settlement airports vs IEM's one-minute ASOS: `fetch`, `compare` (pre-registered precision bar), `live` (delay and count of the public real-time feed). Needs netCDF4 | R-2026-12-16a |
| `50_asos_voice/` | What the ASOS voice reading (whole °C, every minute) would prove, fed to `34_` unchanged: the manager's first pass (superseded) and the Challenger's faithful 5-minute-mean version, the METAR match test, the price path after a crossing and the edge by entry delay. See its README | R-2026-12-16b |
| `51_hk_price_timing.py`, `51_hko_poll.sh` | Hong Kong: when HKO's 10-minute open-data file appears (~8 min after its time) and in which minute of the 10-minute cycle the Hong Kong price collapses (7–9) | R-2026-12-17a |
| `52_pws_vs_airport.py` | Private weather stations (MADIS public mesonet: CWOP/APRS, MesoWest …) within 10–15 km of the settlement airports: `fetch`, `screen` (stage 1 — accuracy against the one-minute ASOS), `trade` (stage 2 — NO once the corrected station reading has passed a bucket's top by m °F, before the report) | R-2026-12-17b |
| `54_who_moves_first.py` | Who trades a bucket toward its death before the report, and on what clock: per city before/after the observation and receipt, UTC minute of the 10-minute cycle, US timing against the ASOS reported (5-min mean) crossing, and the top wallets' lags | R-2026-12-19a |
| `57_tokyo_amedas.py` | Tokyo after JMA's AMeDAS Haneda: `fetch` (10-minute history from JMA's past-data pages, block 0371), `stage1` (accuracy against RJTT's METAR: the same sensor, rounded), `stage2` (pre-registered NO after a reading passes a bucket, entry at slot + 8 min, on `04_`'s minute mids), `timing` (price path around the reading's publication), `above` (YES on the buckets above, sold before the next report), `fills` (real taker fills instead of mids, the rule at real prices, the measured round trip; fetches missing trade lists) | R-2026-12-20a, b, c |
| `58_tokyo_watch.py` | For the owner, by hand, standard library only: `live` prints each new AMeDAS Haneda reading with today's Tokyo book (buckets dead by a report or only by a reading); `day YYYY-MM-DD` a past day (JMA keeps ~10 days) with the nearby buckets' prices after each reading (data-api v2 prices-history) | R-2026-12-20c |
| `60_city_positions.py` | One city's positions export against the price: won vs the sum of entry prices, P&L clustered by event date, the exact chance under right prices (Poisson-binomial) and that chance as the best of ~45 cities, by month and by lead | R-2026-12-26a |
| `59_madrid_aemet_watch.py` | For the owner, by hand, standard library only, AEMET only: `live` asks AEMET OpenData every minute after the hour for Madrid-Barajas (station 3129, LEMD) and prints the new hourly reading in tenths (`ta`, the hour's `tamax`), how late it came, how far it is from the next .5, and today's Madrid book (dead by an hourly reading, or only by the hour's max); `today` the last 24 h with the nearby buckets' prices. Needs `AEMET_API_KEY` (free). Not yet run against the live API | — |
| `56_realtrack_forward.py` | The Real track CSV split at a date: scores what R-2026-12-04a/b wrote down (95–96%, the eight cities to watch, the best cities, "not held", 60–70¢) on the later dates only, the owner's cuts before/after, the Forecaster/Adama physical city groups, confidence × hour, the opposite (YES) trade, and the market-is-right simulation on the later dates (reuses `47_`) | R-2026-12-19c |
| `55_source_latency.py` | Live publish time of two candidate fast sources: `tgftp` (NOAA's raw METAR files' `Last-Modified` per ICAO), `amedas` (JMA's 10-minute `latest_time.txt`), and `compare` (tgftp against aviationweather's `receiptTime` per report). Needs both hosts allowed | R-2026-12-19b |
| `40_nearby_live_by_group.py` | The live nearby paper test (dashboard CSV): at the mid vs at the ask, by spread, by the pre-registered "price waits for the report" groups; the same split on `28_`'s replay | R-2026-11-30b |
| `31_neighbour_peak_lag.py` | Adama: each neighbour's peak-hour lag vs its settlement station (outcome-free filter) | R-2026-11-29h |
| `30_receipt_trades_check.py` | Trades at stale prices around each killing METAR's aviationweather receipt (idea E's kill-test) | R-2026-11-29g |
| `28_nearby_by_city.py`, `29_upwind_fronts.py` | The nearby rule per city on November; upwind cold fronts as an early warning | R-2026-11-29f |
| `25_five_minute_precall.py`, `26_ecmwf_release_window.py`, `27_maker_peak_no.py` | The team's money ideas C, B, D | R-2026-11-29e |
| `23_`, `24_` | Real-track confidence vs price, the gap regression (post-mortem 29.11) | R-2026-11-29d |
| `22_routine_metar_locks.py` | Locks from the routine-METAR settlement reading: do dead buckets ever win, and what are they still priced at when the report is public? Needs `metar_nov/` and `ph/` | R-2026-11-29a |
| `21_wrong_station_check.py` | How often the seeded (wrong) stations of New York, Houston, Dallas and London miss the settled bucket | R-2026-11-28e |
| `17_`, `18_`, `19_` | The team's review of `16_`: statistics (Mr. Mispar), SPECI counts and temperature jumps per station (Adama) | R-2026-11-28d |
| `20_researcher_wallets.py` | **The Researcher's data step** (runs every two days): who profits in temperature markets, how, and whether copying them pays. Public data only, ~1 minute. Writes `../reports/<date>-wallets.md` and `../reports/latest.json` | R-2026-11-28a |
