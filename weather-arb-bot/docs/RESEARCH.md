# Research log

The bot's memory of what was tested, how, what came out, and what was decided.
Code and PRs say *what* the bot does; this file says *what we learned*, including
everything that did not work, so it is not tested again from scratch.

**Rules for this file**

1. **Read it before starting any new research or strategy.** Check whether the idea
   (or a close cousin) is already here.
2. **Every finished piece of research gets an entry, in the same PR** — including
   null results and abandoned ideas. A measured "no" is worth as much as a "yes".
3. Each entry: date · question · data and period · method · result **with the
   numbers as measured** · decision · status · where the code/script is.
4. Do not round, upgrade or soften numbers. If a result was found by slicing the
   same data it is tested on, say so.
5. Scripts that produced a result go in [`research/scripts/`](research/scripts/README.md).

Statuses: **adopted** (in the bot) · **rejected** (measured, did not work) ·
**open** (promising, not proven) · **parked** (not pursued, for a stated reason) ·
**superseded** (replaced by a later entry).

---

## 1. What we know (as of 2026-11-28)

The short version. Each line points to the entries behind it.

1. **The market is well calibrated at the mid.** A bucket priced at X¢ wins about
   X% of the time — at every price band, lead time and distance from the
   forecast that was checked. (R-2026-11-27b, d, e; earlier history §4)
2. **Taking liquidity costs ~2–3.5¢ per share** (median half-spread 2¢ at
   15–70¢, 3.5¢ at 70–85¢; much wider at fast moments). Most edges we found were
   smaller than that. (R-2026-11-27f; §4) Tokyo's real fills give a median
   round trip of 3.7¢. Weather markets also charge takers a fee of
   0.01 × p × (1 − p) per share (≤ 0.25¢), and makers pay none. (R-2026-12-20c)
3. **The bot's own forecast does not beat the market.** On 2,260 settled trades the
   model added no information beyond the price (logistic regression: market
   z = +6.28, model z = +0.32, #111). Buying wherever the model says "more likely
   than the price" loses at every lead time and threshold, for the current model
   and for model v2 (t −2 to −9). (R-2026-11-27c) Very large disagreements are
   the worst: edge ≥ 28pp won 48% (#75); beta, which disagreed more, lost more
   (−13.4% ROI vs −5.0%, #80). **Correcting the models by this morning's errors
   does not change that:** it sharpens the forecast by ~0.05 °C, picking the
   model that tracked the morning best is worse than the 7-model mean, and at
   10–13:00 the market already prices both; the models that are right do track
   the day better, but clearly only from ~11:00, when the market's favourite is
   right far more often. (R-2026-11-30a, c) **Per city and season over six
   months it fails too:** the method said 32%, won 14%, mid 13–14%; 0 of 96
   city-season cells confirmed. (R-2026-12-02a)
4. **The bot's stated confidence is inflated:** "91–92%" won 74%, "95–96%" 78%,
   "97%" 83% (same day); live Real track "~93%" won 66%. A NO at "97%" is just
   the 3% probability floor. (R-2026-11-21a, R-2026-11-27a, R-2026-11-27h)
   **Live Real track 22.11–18.12 (474 buys):** the bot said 94%, it won 61%,
   the price said 68%: −6.5¢/share (t −3.35), −$154 at 5 shares. On the new
   dates 5–18.12 alone it lost −9.4¢ (t −3.19), worse than luck, and every
   idea written down beforehand failed there. (R-2026-12-19c)
5. **Same-day ≥91% looked profitable on May–Nov positions (+3.0¢, t=2.39) but did
   not hold up:** live it made −1.6¢ (107 settled), and on November's shadow
   data the same rule made −1.7¢. (R-2026-11-21a → 27a → 27b)
6. **The money in these markets is made by speed and automation.** The most
   profitable consistent wallet is a bot that buys within ~1 minute of each new
   ECMWF run; another buys NO on buckets already ruled out by the measured
   temperature at 90–97¢ and won 179/179. Copying them an hour later earned
   nothing in the second half of November. (R-2026-11-27g)
7. **Real but fleeting mispricings exist:** after a 20¢+ drop in 15 minutes the
   price recovers within minutes (+2.1¢ after half-spread at 1 minute, ~0 at 5).
   Too fast for manual trading and the book is thin. (R-2026-11-27f)
8. **Edges decay.** Things that worked for a period stopped (the copy-trade window
   closed within November; city-level results do not persist from one period to
   the next). Any rule must be re-checked on new data.
9. **Settlement:** with the correct station, METAR (hourly + SPECI, rounded) matches
   the settled bucket on 98.7% of days. Hong Kong settles on HKO headquarters,
   not the airport the bot reads (15% match) — not fixed. (§4) **Since at least
   2 Nov the rules count routine METARs only — SPECI does not count** — in tenths
   of °C from the T-group. That reading reproduced **1142/1142** settled November
   buckets; counting SPECI as well (as the bot does) got 7 wrong (~9 city-days a
   month). The market prices SPECI crossings about right — nothing to trade. The
   rules name **EGLC** for London and **KDEN** for Denver; the bot's neighbour table
   was built on EGLL and KBKF. **Open.** (R-2026-11-28b, d)
10. **Information the market does not have yet is the only edge with evidence:**
    nearby stations lead the market by ~10–30 minutes (paper test live since
    #135). On 26.11 the market was faster than the neighbours in Asia. (R-2026-11-26a)
    **The market reprices at the report, not when the station's sensor crosses:**
    in the US the archived one-minute sensor reading showed the killing
    temperature ~40 min before the report, worth +13¢/share at the mid on
    November (t 7.9) — but no free live source of it exists. **It held out of
    sample (27.11–8.12): +10.5¢ at +1 min, +6.9¢ at +5 min (t 2.16), but only
    +3.9¢ (t 1.2) after 3¢ paid over the mid.** (R-2026-12-10a) Nothing is left
    after aviationweather publishes, in any of the 48 cities. (R-2026-11-29g, i)
11. **Intraday loses money:** 5,418 settled bets, −1.88pp, t = −3.35 (#113). The one
    rule that survived an out-of-sample test there is **don't buy below a 70¢ ask**
    (−6.35pp and −5.27pp in the two halves); it avoids losses, it creates no edge.
    "Impossible" locks confirmed on Wunderground won only 77.5% (89 bets) at ~80¢
    — the market was right — mostly declared when the max had only touched the
    edge, hence the one-unit lock margin. Entries before the city's usual peak
    won 65% vs 78% (z = 3.0, n = 500, #127); that guard is recorded but **off**.
12. **Polymarket moved resolution from Wunderground to the weather.gov time series**
    (#129, Oct 2026). Several guards were built on "resolves on Wunderground"
    (WU-anchored bias, WU-confirmed locks, the intraday running max scraped from
    WU) and have not been re-checked since. By November the rules had moved
    again: routine METARs on aviationweather.gov, with Wunderground only as the
    fallback if no METAR is published (R-2026-11-28b). The running max and the
    locks now follow the routine METAR and WU is reference only (R-2026-11-29a);
    the bias too (R-2026-11-29b). **Closed** once both are deployed.

The full May–November record — 143 findings, 56 incidents, 33 things tried and
reverted, and 23 places where sources conflict — is in
[`research/history-may-nov-2026.md`](research/history-may-nov-2026.md).

---

## 2. Methods and pitfalls (read before measuring anything)

**The owner's standing rules (1.12.2026):**
- **Weather differs between cities and seasons.** A method that works in one city
  is worth using there even if it fails everywhere else — so a pooled null does
  not close an idea; test it per city (and per season). The separation must rest
  on real, physical reasons. Because ~20 days in a city cannot tell skill from
  luck (with 47 cities a few look excellent by chance), the reasons are written
  down **before** looking, or the city is confirmed on months not yet looked at.
- **Judge a forecast first by its success rate** — when it says X%, does it win
  X%, and does it win more often than the market's price says? Only then ask
  what can be paid: the spread is wide and a bid below the ask may fill, so the
  price is an execution question (the Trader's), not part of whether the
  forecast is right. What is realistic in the book still decides whether an
  alert is worth sending.

- **Score at the price you could actually trade.** Buying NO costs `1 − YES bid`;
  buying YES costs the YES ask. Results "at the mid" overstate by the half-spread.
- **Cluster the t-statistic by market** — buckets of one market are not independent.
- **Several NOs on one city-day are one bet** ("the max is not in these buckets"):
  at most one can lose, and on the days the bot wants two or more, the market's
  two favourites are what it is betting against — one of its NOs lost on 74–82%
  of those days while the bot said ~12%. Report results per city-day, and show the
  multi-buy days separately. (R-2026-12-02b)
- **Split by time** (first half / second half, or months) and report both halves.
  A result that lives in one half is not a result.
- **Slicing finds noise.** With ~60 cells, a few will show |t| > 2 by chance. Say
  when a rule was found on the same data it is reported on, and test it forward.
- **Small samples:** 58 trades at ±5¢ cannot distinguish +5¢ from −2¢.
- **Look-ahead (made twice):** joining shadow prices on `local_hour` without the
  same day picked prices from earlier days and produced a fake +10–16¢. Join on
  the exact snapshot (same timestamp), or require `hours_to_close < 24`.
- **Local calendar:** "same day" means the city's local date. The detector uses
  the server (UTC) date for `days_ahead`; for the rules tested it made little
  difference (912 vs 928 trades, +3.3¢ vs +3.0¢), but it shifts which markets are
  scanned around UTC midnight.
- **pandas traps hit in this repo's research:** `df.size` is the cell count, not a
  column named `size`; parsed timestamps can be in microseconds, so convert with
  `(ts - epoch) // pd.Timedelta('1s')`, not `astype('int64') // 10**9`.
- **Check what a price field means** before using it (CLOB history `p` is the mid,
  checked against the hourly book: inside bid–ask 89%, median |p − mid| 0.05¢).
- **Data sources and quirks:** see [`research/scripts/README.md`](research/scripts/README.md).

---

## 3. Entries — November 2026 (this phase)

### R-2026-11-21a · Same day vs days ahead, by confidence
- **Question:** Is the mistake spreading over too many days ahead? Does a higher
  confidence floor help?
- **Data:** positions export, 30.5–3.11.2026, 3,874 virtual buys (all NO), lead in
  the city's local calendar; entry at the ask.
- **Result:** same day 1,259 buys +1.0¢/share (+$61.6); 1 day −1.6¢ (−$92.1);
  2+ days −1.3¢ (−$96.2). Same day ≥91%: 928 buys, won 76.4%, paid 73.4¢,
  **+3.0¢, t=2.39**, positive in 4/4 quarters (+1.4/+4.2/+2.0/+5.3); every floor
  from 91 to 95 positive in 4/4 quarters; ≤90%: −4.8¢. One day ahead ≥91%:
  896 buys, −2.3¢, negative in all quarters. Win rate rises with confidence on
  the same day (62%→83%) but the price rises with it, so the edge does not.
  Per city: half-1 vs half-2 rank correlation −0.01 (noise); 33/48 cities did
  better same-day than 1-day.
- **Decision:** build the Real track (same day, ≥91%) as a separate, virtual
  track (#141) rather than change the research settings (changing
  `max_days_ahead_for_alert` also slows price polling for 1–3-day markets).
- **Status:** superseded by R-2026-11-27a/b — did not hold up out of sample.

### R-2026-11-23a · Results arrived up to 1.5 days late
- **Finding:** `job_check_resolutions` ran every 24 h from the last deploy and only
  took markets dated before the UTC date. Six 22.11 markets settled on Polymarket
  between 15:21 UTC (22.11) and 09:15 UTC (23.11) were still "open" at 16:53 UTC.
- **Decision:** hourly, as soon as the city's local day ends; skill refresh held to
  once per 20 h; markets >3 days old retried at 00 UTC only (#142).
- **Status:** adopted.

### R-2026-11-23b · Google DeepMind datasets / WeatherNext 3
- **Finding:** the announced datasets (PARDIG precipitation, SatWeave satellite)
  are not useful for daily-max temperature. WeatherNext 3 has a station-trained
  2 m temperature head (~5 km, hourly runs) — potentially relevant — but needs an
  access request; real-time data is under experimental terms whose rules on
  trading were not found; 6-hourly runs land ~8 h after initialisation.
- **Status:** parked (user's choice). Next step if resumed: request access, ask
  weathernext@google.com about trading use, backtest on historical (CC BY 4.0) data.

### R-2026-11-26a · "No Nearby events today"
- **Finding:** not a bug. Replaying `app/nearby/signal.py` on that day's METARs:
  the neighbour condition fired in Tokyo (15:00 local), Seoul (17:00), Singapore and
  Kuala Lumpur (18:00), but the holding bucket was already at 95–99.95¢ — above
  the 30–85¢ band, so by design nothing was recorded. The market was faster.
- **Decision:** per-city "today" tally and status line on the Nearby tab (#143).
- **Scripts:** `13_`, `14_`. **Status:** adopted (the status line).

### R-2026-11-26b · 404 "No orderbook exists" flood
- **Finding:** dozens of tokens per 5-minute run had no CLOB book; none belonged
  to any open or recently closed temperature event (could not be identified from
  the token alone).
- **Decision:** rest such a bucket 1 h; one WARNING naming city/date/bucket (#143).
  **Open:** read that warning in the logs to find out what they are.

### R-2026-11-27a · Real track, live (21–27.11)
- **Data:** Real track CSV, 131 buys (all NO, 130 α), 107 settled.
- **Result:** won 66%, paid 67.9¢, **−1.6¢ ±4.4** (−$8.36). Price ≥70¢: 58 buys,
  81% won, +5.6¢ ±5.1 (+$16.20); price <70¢: 49, 49% won, −10.0¢ ±7.3. 44% of buys
  at 00:xx local (first scan of the new day); none after 13:00 local (by midday
  the price leaves no 15¢ edge). Conf 95–97 +7.8¢ vs 91–94 negative (but higher
  price too).
- **Decision:** no rule change; a Min price filter on the tab so the owner can
  apply a floor manually (#145).
- **Status:** the ≥70¢ slice was then tested on more data → R-2026-11-27b.

### R-2026-11-27b · Does alpha add anything beyond the price? (the 70¢ question)
- **Data:** shadow CSV 1–27.11, event-day live snapshots with spread ≤10¢; one
  entry per bucket at the first hour its NO cost 70–85¢. 2,309 buckets, 1,156
  markets.
- **Result:** all: won 76.0%, paid 77.7¢, **−1.74¢, t=−2.60**. Alpha ≥91% at that
  hour: 455, −2.87¢; alpha rejected: 1,854, −1.47¢. Strategy "α ≥91% and NO
  70–85¢": 558, −1.66¢ (t −0.99); with the bot's 15¢ edge gate: −3.61¢. Negative
  in both halves, in every price band, and every local-hour band.
- **Conclusion:** no long-shot premium at 70–85¢, and alpha does not filter. The
  live +5.6¢ on 58 buys was most likely luck.
- **Status:** rejected (Real track as a money rule). Script `02_`.

### R-2026-11-27c · Model v2 vs the current model against live prices
- **Data:** `/admin/shadow/v2-report` since 2026-10-05 (813,287 rows); buy where the
  model exceeds the price by >5/10/20¢, one entry per bucket at the first hour.
- **Result:** every window and threshold negative for both. Morning of the event
  day, edge>5¢: v2 −1.93¢ (t −4.24, 7,727 entries) vs current −1.48¢ (t −6.51);
  1 day before: −2.20 vs −1.58; 2 days before: −2.94 vs −2.84. v2 is not better.
- **Decision:** do not switch to v2 and do not build a more complex alpha. Better
  weighting of "who was closer" (what v2 does) did not help.
- **Status:** rejected.

### R-2026-11-27d · Buckets far from the forecast
- **Data:** shadow CSV, event day (first hour, 08:00) and the day before (12:00).
- **Result:** at every price band NO's win rate ≈ its price. 2+ levels away,
  first hour: 97–99.5¢ → won 98.5% at 98.5¢; 93–97¢ → 95.1% at 95.4¢; 85–93¢ →
  89.1% at 89.5¢; 70–85¢ → 74.7% at 77.9¢. Same picture at 08:00, the day before,
  both halves. Distance from the forecast is already in the price.
- **Status:** rejected. Script `03_`.

### R-2026-11-27e · Fading hourly price jumps
- **Data:** shadow CSV, consecutive hourly snapshots, event day and day before.
- **Result:** YES +10¢ in an hour → buy NO: +0.1¢ (2,275), next hour back only
  0.6¢. YES +20¢: −2.0¢ (t −2.2) — the jumps were right. Following drops: −2.9¢.
- **Status:** rejected. Script `03_`.

### R-2026-11-27f · Minute-level jumps
- **Data:** CLOB 1-minute history for 12,815 buckets, 1,165 markets, event days
  2–26.11 (local day); costs = median half-spread by price from the shadow book.
- **Result:** 16,485 moves of ≥10¢ in 15 min. Prices revert ~1.6–1.9¢ within
  30–60 min. **YES drop ≥20¢ → buy YES 1 minute later: +4.11¢ at mid, +2.13¢ after
  half-spread (t 3.92), +0.16¢ after a full spread**; 5 minutes later +0.15¢;
  10–15 minutes later negative. Half 1 +0.53¢, half 2 +3.57¢; without the three
  busiest cities +1.87¢; strongest above 50¢ (+6.26¢) and 00–10 local (+10.5¢,
  n=214, found by slicing). Up-jumps: no edge after costs.
- **Decision:** not pursued — needs an automated trader reacting within a minute,
  and the book is too thin (owner's call).
- **Status:** parked. Scripts `04_`–`07_`.

### R-2026-11-27g · What the profitable wallets do
- **Data:** data-api v2 weather leaderboard (week/month/all, top 300 each); the 13
  wallets active in November's temperature markets; 11,165 trades on settled
  markets; prices from the shadow CSV and the minute history.
- **Context:** several all-time "weather" leaders are general traders (sports,
  politics) — not relevant. Consistent leaders earn 0.5–4.5% on volume.
- **WrongBy1Degree:** +$29,036 on $129,765 bought (22.4%), +$15.8k / +$13.2k in the
  two halves. A bot: buys in ~1-minute bursts starting 07:20, 13:30, 19:40, 01:20
  UTC — 20–40 min after each ECMWF run is published — almost all **one day
  before** the event (lead 1: +$27.8k on $109.9k). 71% YES at ~29¢ (won 36%),
  mostly the forecast bucket or 1–2 levels **warmer** than the bot's forecast;
  the bot's own model valued its buys 5.8¢ *below* the price paid. Price +3.3¢
  an hour after its buys (partly its own impact).
- **HighTempTation:** NO only, same day 10:00–14:00 local, 80–97¢ on buckets the
  measured temperature had ruled out: 179/179 won, +$2,992 (9.3%).
- **Bilberry:** a bot buying at :10 past every hour, same-day nights; +7%,
  profit only on the event day.
- **Copying WrongBy1Degree 1 h later** (mid, −2¢ half-spread): +2.92¢ (t 1.75,
  719 markets); events 2–13.11 +6.44¢ (t 2.45), 14–26.11 **+0.03¢**; 1 day before
  +4.02¢ (t 2.15). Copying HighTempTation 1 h later: −1.92¢.
- **Conclusion:** the edge is speed on new information (model runs, observations),
  delivered by bots; the late-follower window closed during November.
- **Open next steps:** (a) paper-test buying the bucket of each fresh ECMWF run for
  tomorrow (the bot already detects model updates and polls Open-Meteo at :20/:50);
  (b) locks at ≥88¢ — first check the intraday alerts the bot recorded but did not
  buy (Intraday Positions export, "Lock" and "alert (WIN/LOSS)").
- **Scripts:** `08_`–`12_`.

### R-2026-11-27h · How the confidence percentages are computed (audit)
- **Alpha** (`app/analyzers/probability_estimator.py`): per-model Student-t (df 6,
  σ 4°F same day +0.5°F/day, blended with 1.3× ensemble spread, clamped 3–7°F,
  ×1.5 for open-ended buckets) around bias-corrected forecasts (14-day EWMA from
  day-ahead errors, default +1.5°F); models weighted 0.5–1.5 by **binary** hit rate
  (90 days, per city and lead) — closeness (MAE) is stored but unused; 70%
  GFS+ECMWF ensemble member counting (Laplace) + 30% models (ensemble weight
  down to 40% when models disagree by >3°F) + 10% Wunderground; nudges toward 50%
  near edges/straddles/missing sources; same-day multipliers (METAR trend, wind,
  PIREP, dew point, sea breeze) that were never validated; clip [3%, 92%];
  normalised across buckets. **YES ≤92%, NO ≤97% (the 3% floor).** No market price.
  A calibrated % is computed (120-day bands) but only displayed.
- **Beta:** per-city/model bias (shrunk n/(n+20)), MAE-based σ (floor 4°F), blocks
  |bias| >5°F, weights 0.7 hit + 0.3 closeness, then **60% beta + 40% market**.
- **Intraday:** a different engine — running max + remaining forecast heating ×
  share of the day left (10:00→17:00), σ by hours to 17:00 (2.2→0.4°F; 0.3 after a
  confirmed peak), locks only when Wunderground confirms with a full-unit margin,
  cap 96% unless locked (98.5%). Buys need ≥94%, entry 70–88¢.
- **Real track** reuses alpha/beta's raw %. **Nearby** has no probability (a rule
  plus a fair-value-by-mid table). **Shadow v2** is research-only.
- **Ten weaknesses listed** (binary weights on 30% only, one global σ, thin tails,
  two bias systems, same-day ignores the running max, untested multipliers, no
  market input, calibration display-only, asymmetric clip, server date).
- **Decision:** not acted on (owner: keep it simple; v2 — which fixes several — did
  not beat the market, R-2026-11-27c).

### R-2026-11-28a · The Researcher (scheduled) — first run
- **What:** an agent (`.claude/agents/researcher.md`) that every two days runs
  `research/scripts/20_researcher_wallets.py` (weather leaderboard → top 20 wallets
  by month P&L → their temperature trades, last 14 days → settlement → P&L, method,
  copy test), writes `research/reports/<date>-wallets.md`, and adds an entry here
  only when something materially changes.
- **Baseline (14 days to 28.11):** WrongBy1Degree +$13,705 on $80,597 (17.0%),
  positive in both halves, same ECMWF-release bursts; copying it 1 h later −1.1¢
  (t −0.25) — the window stays closed. 0x9506… +$6,377 (16.6%), event day, buying
  01:00–05:00 local; copy +1 h +7.2¢ (t 1.52, not significant) — watch. The
  "NO near 99¢" bots earn ~0% on temperature markets.
- **Status:** adopted (research only; nothing trades).

### R-2026-11-28b · The settlement rules as written in November
- **Question:** what exactly settles each market now, and does the bot read it?
  (Found while building Adama's station folder.)
- **Data:** descriptions of the 1,165 closed temperature events, 2–26 Nov (Gamma);
  aviationweather.gov METARs for the 48 settlement airports, last 96 h (to 28.11).
- **The rule (every city except Hong Kong, unchanged 2–26 Nov):** the highest
  temperature in the hourly T-group remark of any **routine** METAR on the
  station's local date, in tenths of °C ("a report whose line begins with SPECI …
  does not count"); body temperature in whole °C if a report lacks the T-group;
  converted to °F where the buckets are °F, rounded half up. Source:
  `aviationweather.gov/api/data/metar`; Wunderground only if no METAR is published
  by 23:59 ET the next day. Hong Kong: HKO "Absolute Daily Max", Daily Extract.
- **Stations:** London **EGLC** (24/24 events), Denver **KDEN** (24/24), New York
  KLGA, Houston KHOU, Dallas KDAL. The bot's neighbour table
  (`app/nearby/stations.py`, built 16 Nov from the live city rows) is keyed on
  **EGLL** and **KBKF**, and the seed has London as EGLL. §4 lists KBKF as Denver's
  rules station in late October, so Denver's rule may have changed since then.
- **SPECI, measured** (`research/scripts/15_speci_vs_routine_max.py`, 96 h to
  28.11): 144 complete station-days, 40 with at least one SPECI; counting SPECI
  changed the settled whole-degree value on **1 of 144 (0.7%)** — KLGA 26.11:
  53→54°F, from a SPECI with no T-group (12°C whole, routine max 11.7°C).
  *Correction:* the first run reported 2 of 113 (1.8%) including KATL 25.11; it
  asked for four stations per request and the API silently stops at 400 records,
  so reports were missing (KATL's 16:52 routine at 8.9°C among them). Found by
  Mr. Mispar's cross-check; the script now asks one station at a time. The full
  November check is R-2026-11-28d.
- **Why it matters:** the bot's METAR collector stores whichever report is latest
  when it polls (`app/collectors/metar_collector.py`, `data[0]`, no `metarType`
  filter), so SPECI reports enter its running max. On those days it can treat
  a bucket as reached when the settled value has not reached it — exactly the
  case of locks declared when the max "only touched the edge" (§1 item 11).
  Hypothesis, not measured.
- **Decision:** none yet — needs the owner. Candidates: (1) check the station audit
  for London and Denver on the admin screen; (2) measure SPECI-only maxima against
  the settled intraday lock bets; (3) if confirmed, ignore SPECI in the running max.
- **Status:** open.

### R-2026-11-28d · SPECI: settlement check on all of November, and a trading test (team review)
- **Question:** is "routine METARs only" exactly the rule; how often does counting
  SPECI (as the bot does) give the wrong bucket; does the market misprice SPECI?
- **Data:** every closed temperature market 2–26 Nov except Hong Kong (1,142 city-days,
  48 airports); November METARs from aviationweather.gov history (`date=`+`hours=`,
  one station, 4-day windows); 1-minute mids from `ph/`.
  Scripts `16_` (check), `17_` (Mr. Mispar's statistics), `18_`/`19_` (Adama's counts).
- **Rule:** routine-only reproduced the settled bucket on **1142/1142** (error ≤ 0.32%,
  95%); counting SPECI too: 1135/1142. The 7 days where the two differ all went to
  routine-only (p = 0.016). Station, T-group tenths and half-up rounding confirmed.
- **Exposure:** 7/1142 → **≈ 8.8 affected city-days a month (95% 3.6–18.1)** across 48
  cities, November rate. The bot only sees a SPECI if it is the latest report when it
  polls (every 5 min), and per the Challenger only 2–3 of the 7 fell inside its 70–88¢
  entry window — so ~2 bets a month at November's rate, likely more in convective
  seasons.
- **Why SPECIs run warm (Adama, from the raw reports):** they are triggered by the same
  events that make short warm spikes — cloud breaking (Houston 3.11, Chicago 6.11),
  gusts ahead of rain (NYC 12.11), a front at midnight (Ankara 24.11) — or they are a
  rounding artifact: a SPECI without a T-group reports whole °C (Atlanta 4.11: "22"
  vs routine 21.7°C). Mexico City (226 SPECI of 893 reports) and Cape Town (68/729)
  appear to send a SPECI when the temperature jumps ~2°C (+2/+3°C in 59 MMMX SPECIs;
  national practice not checked); they inflate crossings but rarely move the final
  bucket. The half-hourly European/Asian stations sent none in this feed.
- **Trading test:** the 7 days look dramatic (losing bucket bid to 55–96¢ within 5 min)
  but were picked on the outcome. Over all 114 real-time SPECI crossings (42 in
  Mexico City): the crossed-into bucket was priced 0.229 at +5 min and won 25%
  (+2.6¢ at the mid, t 0.80); the routine-max bucket 0.051, won 4% (−0.8¢, t −0.38).
  Largest |t| of 20 slices 1.46 vs 2.12 expected by chance; Holm p = 1.0. Halves flip
  sign (crossed-into: −2.7¢ then +7.5¢; routine-max: +3.6¢ then −4.8¢). +1-minute
  results are look-ahead (observation time ≠ publication time). A +3¢ edge would
  need ~800–1,300 events (6–9 months).
- **Challenger's conditions** (log C-2026-11-28a): (1) fixing METAR alone may not fix
  locks — the official running max takes Wunderground's high whenever it is higher
  and locks need WU confirmation; WU likely includes SPECI and is not the settlement
  source any more; (2) the daily max is computed in ≥5 places — one shared filter on
  the max queries only, never in the parser/collector (the nearby signal needs SPECI);
  (3) store every report (`hours=2`), not only the latest, so a routine report hidden
  behind a quick SPECI is not lost; (4) London/Denver first — if the live rows read
  EGLL/KBKF, all London events were on the wrong station, and EGLC/KDEN were scored as
  *neighbours* in the nearby paper test.
- **Decision:** SPECI trading — **parked** (noise). Bot fix — **open, needs the owner**:
  station audit for London/Denver first; then a settlement-true running max (routine
  METAR, WU only as fallback) after checking WU on one of the 7 days.
- **Status:** open.

### R-2026-11-28e · The seed resets four cities to the wrong station on every start-up
- **Found:** the owner's screenshot of the admin cities table (28.11) shows London
  **EGLL** and Houston **KIAH**; the rules settle on EGLC and KHOU. Denver reads KDEN
  (correct under the November rules).
- **Cause:** `app/utils/seed.py` runs at every start-up (`app/main.py`) and, for
  each of its 12 cities that already exists, **overwrites `primary_icao` and
  `reference_icao` with the seed values**. Four seed values are not the rules'
  stations: London EGLL (rules EGLC), New York KNYC (KLGA), Houston KIAH (KHOU),
  Dallas KDFW (KDAL). Every deploy since the #135 station fix put them back — the
  neighbour table, generated from the live rows on 16.11, still shows KLGA, KHOU
  and KDAL. New York and Dallas are inferred from the seed, not seen on screen.
- **How wrong those stations are** (`research/scripts/21_wrong_station_check.py`,
  24 November days each): the seeded station's daily max gives the settled bucket
  on **New York 10/24 (42%), Houston 14/24 (58%), Dallas 12/24 (50%), London 19/24
  (79%)**; the rules' station (routine only) 24/24 in all four. Daily-high
  differences reach −3..+3°F (KNYC), −5..+3°F (KIAH), −2..+1°F (KDFW), −1..+2°C (EGLL).
  How many November days each city actually ran on the wrong station depends on the
  deploy dates (not measured).
- **What it touches:** for those cities, everything keyed on `primary_icao` — the
  intraday running max and locks, the METAR bias, the nearby-station signal (New
  York on KNYC has no neighbours), the resolution reference figures.
- **Also seen:** Lucknow's reference station is the literal text "ICAO" (the bot polls
  a METAR for "ICAO" every 5 minutes; harmless, but should be cleared). Hong Kong
  reads VHHH (known, §1 item 9).
- **Owner's full screenshot (28.11, 48 rows):** 43 cities on the rules' station;
  New York KNYC, Houston KIAH, Dallas KDFW, London EGLL wrong as predicted; Hong
  Kong VHHH (known); Lucknow reference "ICAO"; **Moscow missing** (24 Moscow events
  in November).
- **Fix (owner approved 28.11; Challenger C-2026-11-28b "survives with
  conditions"):** the seed only inserts missing cities and fills empty fields —
  never overwrites; seed values corrected; migration `036_settlement_stations`
  moves the four rows once (guarded by the old value; old primary kept as the
  reference; Wunderground URL follows) and clears Lucknow's "ICAO"; Moscow added
  (UUWW, Europe/Moscow) **blacklisted and with intraday off** until it has ~5 days
  of history. In November UUWW's SPECI never raised its daily max (0/25 days),
  so the SPECI concern does not apply there. Checked on a real Postgres 16 loaded
  with the 48 live rows: after `alembic upgrade head` and the new seed, all 49
  cities read the rules' station (HK aside); a second seed changes nothing.
- **After deploy, expect:** London has no EGLC history (it was never collected), so
  its bias is the +1.5°F default for ~5 days and its running max starts at the
  deploy — deploy at London night (≈ 02:00–09:00 Israel) or ignore London intraday
  that day. New York, Houston and Dallas have full history (the right stations were
  their references). Positions open in those four cities are re-estimated on the
  new station — possible exit alerts. The nearby paper test drops London and gains
  New York, Houston and Dallas: do not pool its data across the deploy.
- **Status:** adopted — PR #149 merged 28.11.2026 22:01 UTC (deployed minutes later).
  London's first full day on EGLC is 29.11. Data from before and after this time
  must not be pooled for these four cities.

### R-2026-11-29a · Locks from the settlement reading; the running max follows the rules
- **Question:** with the rules settling on the highest routine METAR, are locks
  built on that reading safe, and is there money in them? And what should the
  bot's running max be?
- **Data:** every closed November market except Hong Kong; the rules' stations'
  routine METARs replayed in time order; 1-minute mids. Script
  `research/scripts/22_routine_metar_locks.py`.
- **Result:** 6,502 buckets became "dead" (the routine max already past their top)
  — **0 of them won**; 10 open-ended top buckets "locked" — 0 lost. But the market
  already knows: a dead bucket's YES mid was 5.59¢ ten minutes before the report,
  **0.30¢** when it was public (obs + 5 min), 0.09¢ five minutes later, 0.05¢ after
  an hour; ≥5¢ five minutes after publication in 5 of 6,502. A correct lock is
  worth ~0 to a follower; a wrong one costs 70–88¢ a share. (Consistent with the
  wallet that bought NO on ruled-out buckets at 80–97¢ and won 179/179: it was
  faster, and copying it an hour later lost — R-2026-11-27g.)
- **Change (owner: "continue with what's missing"; Challenger C-2026-11-29a
  "survives with conditions"):**
  1. Every daily-max reader counts routine METARs only (`app.models.metar.routine_only`):
     running max, minutes since the max, the resolution reference figure, the
     bias SQL, the daily peaks.
  2. The METAR collector stores every report of the last 2 hours, so a routine
     report followed by a SPECI within one poll is no longer lost.
  3. The official running max is the routine METAR max. **Wunderground no longer
     raises it** (reference only), and **locks stay statistical** — no hard
     "impossible" lock (`wu_confirmed` is always False). A soft lock reaches the
     94% buy threshold only ~3.5°F past the edge (NO certainty capped at 96%).
  4. Neighbour table: London re-keyed to EGLC, Denver to KDEN, Moscow added.
- **Checked:** tests fail before / pass after — the Chicago 6.11 shape (SPECI
  48.9°F vs routine 46.9°F) in every reader; the real detector bought NO at 80¢
  on a Wunderground 96°F high with METAR 92°F inside the bucket, and buys nothing
  now. 1112 passed.
- **Expect after deploy:** fewer intraday locks and buys; for buckets just past the
  max the intraday probability is soft (~4–23%, not 1.5%) — conservative, and a
  YES at that price is blocked by the buy floors. The shadow study's `intraday_p`
  and the intraday rows change meaning at the deploy: do not pool across it.
- **Open → done:** the WU-anchored bias path — R-2026-11-29b.
- **Status:** adopted — PR #150 merged 29.11.2026 07:40 UTC. Do not pool intraday or
  shadow `intraday_p` data across that time.

### R-2026-11-29b · The bias is anchored on the settlement reading; the Wunderground path removed
- **What:** `get_station_bias` preferred a Wunderground-anchored overall bias (WU's
  observed high − the T-1 NWP average) because "Polymarket resolves on WU". The
  rules settle on routine METARs, so the bias is now the METAR bias (routine only
  since R-2026-11-29a), else the +1.5°F default. The WU path is **removed**, not
  kept as a fallback (Challenger C-2026-11-29b): its "actual" was a regex on a
  scraped page, keyed on the UTC date, of unknown sign against METAR (§4 conflict
  3), and for a station that just changed it measured the old station.
- **Also fixed:** `float(bias_f or 1.5)` in five places turned a measured bias of
  exactly 0.0 into +1.5°F; one helper (`overall_bias_f`) now treats only a missing
  value as the prior.
- **Reach:** per-source biases were already METAR-based and the estimator prefers
  them, so the overall bias mattered for sources without their own value, the base
  of the intraday cluster boost and the alert text. Expect no better results from
  this alone (§1 item 3) — it is consistency, not an edge.
- **London:** until EGLC has 5 days of history (≈ 4.12) London's bias is the +1.5°F
  default and it has no per-source biases. (Before this change it was most likely
  on the WU path, i.e. mostly EGLL data.)
- **Tests:** METAR +2°F vs WU +6°F → 2.0 (old code 6.0); London's shape → default
  (old code: the WU value); a zero bias stays 0.0 (old code 1.5). These failed on
  the pre-fix code; 1120 passed.
- **With this, nothing in the decision path assumes Wunderground settles any more**
  (§1 item 12). Wunderground stays as a forecast source and as reference text.
- **Status:** adopted when merged.

### R-2026-12-26a · Cape Town's positions: 36 of 41 won — real, or the best of 45 cities?
- **Owner (26.12):** "what do you say about the results in this file?" The
  file is a positions export filtered to Cape Town.
- **Data:**
  - 41 settled NO positions (α, 5 shares), event dates 24.9–24.12.2026.
  - Entry at the ask, as in the positions export (R-2026-11-21a).
  - Script `60_` (P&L per share, t clustered by event date; exact
    Poisson-binomial chance with every entry price taken as right).
- **Result:**
  - **Won 36 of 41 (88%); the prices paid expected 73% (29.8 wins).**
  - +15.1¢/share (t +2.84), +$31.00 at 5 shares.
  - If every price were exactly right, ≥ 36 wins has a chance of **0.017**.
  - **But the file is one city, picked after looking.** With ~45 cities each
    taking that chance, some city does this well **≈ 53% of the time**. This
    is a rough bound: it treats the cities as independent and of equal size.
  - **By month:** September 4/5; October 13/13 (+25.7¢); November 13/15
    (+16.3¢); **December 6/8, 75% against 73%, +2.0¢**. The lead is gone in
    the latest month.
  - **By lead:** same day 11/11; 1 day ahead 12/15 (+7.9¢); 2+ days ahead
    13/15 (+13.1¢).
  - **Earlier evidence on cities:**
    - city results have not carried over between periods (correlation +0.07
      to +0.11, R-2026-12-04a and R-2026-12-19c; §1 item 8);
    - in the Real track, Cape Town won 4 of 6 (67%, −4.0¢, R-2026-12-19c);
    - Adama's pre-registered site list puts Cape Town among the stations that
      "decouple" from the regional weather (R-2026-12-01b). That is a reason
      to trust the model *less* there, not more.
- **What would settle it:**
  - (a) The positions export for **all** cities, so that Cape Town's rank
    and the persistence of city results (Sep–Oct against Nov–Dec) can be
    checked in the same file.
  - (b) A forward check registered now, before its data exists.
    - Sample: a NO near 73¢ has a per-share sd of ~0.45, so **+15¢ at t ≥ 2
      needs ~36 positions** (~3 months at ~13 a month), and +5¢ needs ~320.
- **Decision:** none; the owner's call. Nothing was changed in the bot.
- **Status:** open.

### R-2026-12-23d · In which cities does the price wait for the report? 15 cities, December — the list for a sensor feed
- **Owner (23.12):** Tokyo is useful only while the owner sleeps; Helsinki's feed is already traded. Move to the next cities.
- **Method (`research/scripts/61_who_leads_the_report.py`):** 24.11–22.12. For every bucket killed by a routine METAR (the first one above the bucket's top), take the first taker trade with YES < 5¢ after YES ≥ 15¢ within 30 min, and its time relative to the killing METAR's observation time. Tape: data-api v2 trades. METARs: IEM. No weather feed is needed.
- **Results** (collapses; share **before** the report's observation time; median lag):

  | city (station) | collapses | before obs | median |
  |---|---|---|---|
  | Amsterdam (EHAM) | 12 | 100% | −6.9 min |
  | Helsinki (EFHK) | 14 | 86% | −3.8 |
  | Tokyo (RJTT) | 29 | 83% | −2.7 |
  | Busan (RKPK) | 30 | 83% | −6.6 |
  | Seoul (RKSI) | 28 | 79% | −5.6 |
  | Paris (LFPB) | 20 | 65% | −2.8 |
  | Milan (LIMC) | 25 | 52% | −4.6 |
  | Madrid (LEMD) | 30 | 37% | +4.1 |
  | Moscow (UUWW) | 20 | 30% | +0.3 |
  | Warsaw (EPWA) | 25 | 28% | +1.1 |
  | Munich (EDDM) | 27 | 22% | +1.0 |
  | Ankara (LTAC) | 31 | 19% | +1.2 |
  | Tel Aviv (LLBG) | 24 | 12% | +1.6 |
  | London (EGLC) | 19 | 11% | +1.4 |
  | Istanbul (LTFM) | 21 | **0%** | +1.1 |

- **Reading it:**
  - Tokyo and Helsinki, where we *know* a free 10-minute feed of the settlement sensor is traded, sit at 83–86% before the report. Amsterdam, Busan, Seoul and Paris look the same: someone there very likely has the sensor between reports too (KNMI, KMA, Météo-France publish such data). A new free feed in those cities would race traders already there, as in Tokyo (R-2026-12-20a) and Helsinki (R-2026-12-23c).
  - Istanbul, London, Tel Aviv, Ankara, Munich, Warsaw and Moscow wait. There the market moves ~1–1.6 min **after** the observation, i.e. on the report itself, and nobody trades between reports. This agrees with R-2026-11-29i (November, other method).
  - **Only in these cities could a sensor feed still pay.** All of them are in daytime while the owner is awake.
- **Known so far for the waiting cities:** Munich (DWD) 30–55 min late, rejected (R-2026-11-29j). Tel Aviv: no IMS station at the airport (R-2026-11-29j). Madrid: AEMET hourly, ~1 h late; SYNOP hourly (R-2026-12-23a). London (EGLC): no public Met Office feed known. **Not yet checked:** Istanbul and Ankara (MGM, Turkey's service publishes airport observations on mgm.gov.tr) and Warsaw (IMGW public data). Moscow: nothing free known.
- **Caveat:** "before the observation" can also be anticipation (a steady rise priced before the report). Medians of −3 to −7 min in the fast group, against a tight +1 min in the waiting group, point to a feed, not anticipation. n is 12–31 per city.
- **Status:** open. Next: MGM (Istanbul LTFM, Ankara LTAC) and IMGW (Warsaw EPWA), when their hosts are allowed.

### R-2026-12-23c · Helsinki: NO on a bucket an FMI reading has killed, at real fills — PRE-REGISTERED (written before any price was read)
- **Why now:** the trade tape (`data-api v2 /trades?condition=`) is kept (November trades still served on 23.12), FMI's archive and IEM's METARs too. So the test runs now on a month instead of collecting for weeks (Challenger, 23.12).
- **Data:** 24.11–22.12 (Helsinki local dates), every settled Helsinki bucket. FMI 10-minute `t2m` (fmisid 100968); EFHK routine METARs (IEM), counted from obs + 1.5 min (tgftp's EFHK lag, R-2026-12-19b); taker trades of each bucket (default tape).
- **Rule:** bucket "T°C" or "T°C or below". The trigger is the first between-report FMI reading (:00/:10/:30/:40 UTC) at which the day's running FMI max ≥ T + 0.5 + m, while no METAR counted so far exceeds T. Publication = slot + 3.3 min (main), + 5 min beside it. Entry = the first taker trade on that bucket ≥ 60 s after publication that buys NO or sells YES, with YES ≥ 3¢, at that trade's NO price. One entry per bucket.
- **Margins:** m = 0.1 (reading ≥ T + 0.6, the page's "dead" rule) **main**; m = 0 and m = 0.5 beside it.
- **Score:** NO pays 1 if the bucket lost. P&L per share = payout − NO price (fee ~0.1¢, noted, not deducted). t clustered by day.
- **Pass:** ≥ +2¢/share with t ≥ 2 on the main cell; then again on a later period on its own before anything is built.
- **Results (run once, after the commit above):** 290 buckets with a top, 30,797 taker trades.
  - **m = 0.1 (main), publication +3.3 min: 6 entries on 6 days, NO won 5, −7.45¢/share (t −0.45). Fails.** The loss: 17.12, 3°C. The 00:10 reading was ≥ 3.6, NO was bought at 89.7¢, and no report ever showed 4, so the bucket won (−89.7¢). The five wins made +3 to +15¢ each.
  - +5 min: 5 entries, −11.75¢ (t −0.60). m = 0: 17 entries, NO won 14, −0.72¢ (t −0.09); +5 min −3.34¢. m = 0.5: 0 entries, as in Tokyo.
  - Fills came 4–8 min after the reading's time at NO 85–97¢: the market had already priced most of the death and kept the doubt that a between-report peak never reaches a report.
- **What it means:** the same result as Tokyo (R-2026-12-20a, c). The feed is faster than JMA's, but the edge in the in-between reading is spent by the time a fill is possible, and the one false trigger in six costs more than the rest win. For the owner's page, a reading between reports is a **brake** ("dead?"), not a NO signal. Nothing to collect.
- **Status:** rejected.

### R-2026-12-23b · Helsinki: FMI's 10-minute reading is the METAR's sensor, out ~3 min after its time; the price already moves between reports
- **Owner (23.12):** opened opendata.fmi.fi (and KNMI) to these sessions; KMA and Météo-France were still refused. Follows R-2026-12-23a.
- **Data:** FMI 10-minute `t2m`, Helsinki-Vantaa airport (fmisid 100968), 23.11–23.12, 4,393 readings; EFHK routine METARs from IEM (1,465, all at :20 and :50); Helsinki minute prices (data-api v2 `prices-history`, losing buckets of 24.11–22.12). Script `research/scripts/60_helsinki_fmi.py`.
- **(a) Same sensor?** The METAR equals the FMI reading at the same minute, rounded half up, on **1,389 of 1,464 (94.9%)**. Of the 75 misses, 67 are readings within 0.1° of a rounding boundary (fraction .4/.5/.6), so it is the same instrument, with the METAR's value taken a moment apart. Offsetting FMI by ±10 min is worse (92.5% / 90.0%). The METAR day max equals the rounded 10-minute day max on 27 of 31 days; on the other 4 the 10-minute series peaked between reports (as in Tokyo, R-2026-12-20a).
- **(b) How fast?** Polling every 15 s: the 12:40 UTC slot appeared at **+2.6 min**, 12:50 at **+3.3 min** (2 slots so far; the poll continues). That is faster than Tokyo (+6.6–7.0). The owner's single page load (≤ 8.5 min) was FMI's 10-minute HTTP cache (`max-age=600`): a fresh URL per poll is needed. EFHK reports at :20/:50, so the :00/:10/:30/:40 readings come 7–17 min before the next report.
- **(c) Does the price wait for the report?** `prices-history` returned minute data only for ~15–22.12 (most older series were empty). Losing buckets whose YES fell from ≥ 15¢ to < 5¢ within 30 min: **10 collapses on 8 days**. 4 fell in a METAR cycle at minute 1–3 after :20/:50; **6 fell between reports**, at minute 5–8 of a :00/:10/:30/:40 cycle, i.e. 2–5 min after FMI publishes. Someone already trades on the in-between readings (or a source as fast). n is small.
- **What it means:** Helsinki is Tokyo with a faster feed. FMI's reading is the settlement sensor, it is free and ~3 min late, but the market already reprices between reports a few minutes after it. Any window is ~2–5 min, for a human on a phone or a bot, on one book (~$87k liquidity on 23.12). Whether anything is left after costs needs a pre-registered test like R-2026-12-20a on more days of minute prices. Collecting them forward costs nothing.
- **Status:** open. Helsinki tab added to the phone page (`docs/watch/`).

### R-2026-12-23a · Which other city has a fast official decimal feed, like Tokyo? — candidates, not yet measured
- **Owner (23.12):** Madrid gives no speed. AEMET's hourly reading arrived 60–80 min late, so its API is no faster than the web page. Barajas' hourly SYNOP (WMO 08221, in tenths) was on Ogimet within 34 min of 09:00 UTC (one reading, from the owner's phone), and the METAR is still first. Find a city with better data.
- **Measured here:** only the settlement station and the book, from Gamma on 23.12 (liquidity summed over buckets): Helsinki EFHK $87k, Paris LFPB $94k, Amsterdam EHAM $62k, Seoul RKSI $150k, Busan RKPK $112k, Toronto CYYZ $29k, Wellington NZWN $161k, Warsaw EPWA $85k.
- **Not measured:** every national service is refused by this session's proxy (opendata.fmi.fi, api.dataplatform.knmi.nl, public-api.meteofrance.fr, apihub.kma.go.kr, amo.kma.go.kr, dd.weather.gc.ca, danepubliczne.imgw.pl, api.met.no, www.ogimet.com, opendata.aemet.es).
- **Candidates, ranked by prior knowledge:**
  1. **Helsinki (EFHK):** FMI open data, no key, 10-minute observations in tenths for Helsinki-Vantaa airport (fmisid 100968). FMI is Finland's aviation weather provider, so the station is probably the METAR's sensor.
  2. **Seoul (RKSI) / Busan (RKPK):** KMA's aviation office publishes AMOS one-minute observations for its airports; API with a free key at apihub.kma.go.kr. Largest books on the list.
  3. **Paris (LFPB):** Météo-France public API, free key; 6-minute data for Le Bourget.
  4. **Amsterdam (EHAM):** KNMI 10-minute in-situ data, free key; KNMI runs Schiphol's sensors. R-2026-11-29i: the Amsterdam price already falls *before* the report (29% left), so someone probably trades it already.
  - Ruled out or weak: Warsaw (IMGW public data hourly), Wellington (no free MetService feed known), Toronto (ECCC SWOB for CYYZ uncertain), plus those already rejected (Munich, Singapore, Tel Aviv, Hong Kong, Madrid).
- **The bar, from Tokyo and Hong Kong:** a feed is worth something only if (a) at the METAR minutes it matches the METAR ≥ 95% (same sensor); (b) it publishes readings *between* reports quickly; (c) the price in that city still waits for the report. Tokyo met (a) and (b) and failed (c): nothing was left after AMeDAS (R-2026-12-20a). (c) can be measured with `35_` once a city has a candidate.
- **First measurement, Helsinki (owner's phone, 23.12):** FMI's 10-minute `t2m` for fmisid 100968 comes in tenths, with no key, in the phone's browser. The response stamped 12:18:32 UTC already held the 12:10 reading, so it was **≤ 8.5 min** old, about Tokyo's ~7 min. EFHK's routine METARs are at :20 and :50, so the readings at :00/:10/:30/:40 fall between reports. A Helsinki tab was added to `docs/watch/` (the phone page). (a) and (c) are still open.
- **Next:** measure (a)–(b) on Helsinki first. That needs either the owner's phone or the hosts above allowed in this environment's network settings.
- **Status:** open.

### R-2026-12-21a · Why a Haneda reading reaches us ~7 minutes late
- **Owner (21.12, running `58_ live` in Colab):** why is there a gap of about
  7 min between a reading's time and when it is printed?
- **Measured (one slot each, 21.12):**
  - The 18:10 JST slot: JMA wrote the map file at +5.38 min, Haneda's point
    file at +5.48 and `latest_time.txt` at +5.65.
  - The 18:20 slot: the point file was written at +6.6 min.
  - On 19.12 `latest_time.txt` ran at +6.6–7.0 (R-2026-12-19b).
  - **The files sit behind CloudFront with `cache-control: max-age=60`.** A
    reader can get the old copy for up to another minute: the 18:20 file was
    first served to us 55 s after it was written.
- **So the gap:**
  - 5.5–7 min for JMA to write the file;
  - plus up to 60 s of CDN cache;
  - plus the script's polling interval.
  - Not the script.
- **Change to `58_ live`:**
  - It polls Haneda's own point file every 5 s with `If-Modified-Since` (a
    cheap 304 when unchanged), instead of `latest_time.txt` every 20 s.
  - It prints when JMA wrote each reading.
  - This saves ~10–25 s; nothing can remove JMA's own delay.
  - Bypassing the CDN cache (a changing query string on every poll) was not
    done: it would load JMA's origin server every few seconds.
- **Owner's manual trades:** the owner keeps a journal (a private Sheet, not
  in this public repo) so that his own Tokyo trades can be judged once there
  are enough of them. First entry 21.12: NO on 5°C after the 17:50 reading
  (5.7, the 17:30 report had read 5.4). The 18:00 report read 5.6 → 6, and it
  won.
- **Status:** answered.

### R-2026-12-20d · When Tokyo reaches its daily maximum, in Israel time
- **Owner (20.12):** at what Israel hours does Tokyo reach its peak?
- **Data:** AMeDAS Haneda 10-minute readings.
  - November 1–30 from JMA's past data, plus December 10–19 from JMA's live
    files; 37 days with full data.
  - The report max is taken from the :00/:30 readings rounded, i.e. RJTT's
    METAR (R-2026-12-20a). `57_ peaks`.
- **Result:**
  - **On 10 of 37 days the report max came at 00:00 JST.** The day only
    cooled: a front, or the cold season. That is 17:00 in Israel the evening
    before.
  - **On the other 27 days, the first time the report max is reached:**

    | | p10 | p25 | median | p75 | p90 |
    |---|---|---|---|---|---|
    | JST | 10:30 | 11:30 | 13:00 | 14:30 | 16:30 |
    | Israel (winter, UTC+2) | 03:30 | 04:30 | 06:00 | 07:30 | 09:30 |

  - In Israel's summer time (UTC+3) subtract 6 hours from JST, not 7. The
    season's own peak hour will differ too; this is November–December only.
- **Status:** answered.

### R-2026-12-20c · What we know about the order book and costs — and the Tokyo rule at real fill prices
- **Owner (20.12):**
  - What order-book or cost data do we have to replay exactly what was on
    offer, or is it all assumption? Is there room to get in before everything
    jumps?
  - Are "costs" fees, and do fees exist at all?
  - He also wants a link or a script to play with Tokyo by hand.
- **What data exists:**
  - **(1) Every executed trade:** data-api v2 trades, with price, size, side,
    time and wallet.
  - **(2) Minute prices:** `04_` used CLOB `/prices-history`. That endpoint now
    answers "retired" (seen 20.12). The replacement is
    `data-api.polymarket.com/v2/prices-history?token_id=…&start=…&end=…&bucket_seconds=60`,
    paged with `cursor`. `04_` will need that change before its next run.
  - **(3) Best bid/ask, only when the bot wrote it down:** shadow and Real
    track CSVs, and gamma's `bestBid`/`bestAsk` now.
  - **(4) No historical order book (depth).** Polymarket serves only the live
    book. Depth history exists only if recorded live.
  - So a cost is never pure assumption, but no replay can know the full depth
    at a past minute.
- **Fees (checked on a live Tokyo market, 20.12):**
  - `feesEnabled: true`, `feeType: weather_fees`,
    `feeSchedule {rate 0.01, exponent 1, takerOnly true, rebateRate 0.25}`.
    The November Tokyo markets in `gamma/` also carry `feesEnabled: True`.
  - Polymarket's fee docs (seen through search results; docs.polymarket.com is
    not reachable from these sessions) give **fee = shares × rate × p × (1 − p)**.
    That is ≤ 0.25¢ per share at p = 0.5, and ~0.1¢ for a NO near 85–97¢.
  - It is charged on taker orders only. Makers pay none, and rebateRate 0.25
    is presumably the makers' share of the fees as rebate.
  - Third-party write-ups mention an earlier exponent of 0.5 for weather; even
    then it is < 0.4¢.
  - **Fees are not what costs money here; the spread is.**
- **The spread, measured on real Tokyo fills** (`57_ fills`): opposite taker
  trades on one bucket ≤ 60 s apart, YES 10–90¢, 09–17 JST, n 623. The round
  trip is **median 3.7¢** (p25 0, p75 8.1). R-2026-12-20b's 4¢ was about right.
- **"Room to get in" — R-2026-12-20a's rule at real fill prices:**
  - Trigger m = 0: an in-between reading ≥ T+0.5 before the METAR. That was 60
    buckets in November.
  - The trade lists for the buckets that did *not* die were fetched too. The
    earlier cache held only buckets that died, which hid the losers.
  - **The real fills, by window around the reading's publication** (NO bought
    or YES sold at YES ≥ 3¢; result = what those fills made at settlement):

    | window | fills | buckets | NO paid | result |
    |---|---|---|---|---|
    | 10–0 min before publication | 242 | 21 | $5,281 | −$386 |
    | first minute after | 51 | 15 | $1,531 | +$44 |
    | 1–3 min after | 82 | 13 | $1,930 | −$432 |
    | 3 min after → METAR receipt | 439 | 15 | $3,882 | −$748 |

  - **So yes, there was room:** after publication people still bought NO on 13–15
    buckets, ~$5,800 of it.
  - **But it lost money in total.** The fills on buckets the next report did
    not kill wiped out the wins.
  - **The rule itself:** buy NO at the first real fill ≥ 60 s after publication,
    one per bucket. 17 buckets, NO won 13, **−6.1¢/share (t −0.62)**; the fee
    is ~0.11¢/share.
    - The 4 losses were bought at YES 5¢, 10¢, 47¢ and 52¢ and lost 95¢, 90¢,
      53¢ and 48¢ per share.
  - What decides it is not speed. **The in-between reading that a report does
    not confirm** does. Where some price is still left after publication, the
    market is pricing exactly that doubt, and correctly.
  - With m = 0.5 there were no false triggers, but no fills after publication
    either.
- **For the owner, by hand:** `58_tokyo_watch.py` (standard library only).
  - `live` prints each new Haneda reading with today's Tokyo book, marking
    buckets dead by a report or only by a reading.
  - `day YYYY-MM-DD` shows a past day (JMA keeps ~10 days): every reading and
    the nearby buckets' prices 1 and 10 min after publication.
  - Live JMA table: https://www.jma.go.jp/bosai/amedas/#area_type=offices&area_code=130000&amdno=44166&format=table10min
- **Status:** answered.
  - The rule at real prices loses, as at the mids.
  - Recording the live book (depth) around Tokyo's readings would be the only
    way to replay the depth exactly. That was not done, and was not proposed.

### R-2026-12-20b · Tokyo: buy the buckets *above* on a new AMeDAS high, sell before the next report? — pre-registered, results at the end
- **Owner (20.12):** "maybe there is money in the buckets above, selling at a
  profit before the next report?"
- **What is different from before:**
  - R-2026-11-27f (minute jumps) found no edge in following up-moves, but
    triggered on the price.
  - This test is triggered by the settlement sensor's own reading (R-2026-12-20a)
    before the next report.
  - It is scored on the price move, not on settlement.
- **Data:** as R-2026-12-20a (November, 23 days of Tokyo minute mids). `57_ above`.
- **Rule (fixed before running):**
  - **Event:** an AMeDAS slot whose running max, rounded half up, gives a value
    V above every METAR so far that day.
  - **Slots:** :10/:20/:40/:50 main; :00/:30 reported beside.
  - **Buy:** YES on bucket V (main) and on V+1 (beside), at slot + 8 min, at
    the minute's mid. Only at YES mid 5–90¢; one entry per bucket per day.
  - **Sell:**
    - main: at the next routine METAR's observation minute, before anyone can
      know it;
    - beside: at obs + 3 min and at entry + 10 min.
  - **Score:** P&L = mid out − mid in − round-trip cost. Cost 4¢ main (2¢ each
    way, §1 item 2); 0¢ and 6¢ beside. t clustered by day.
  - **Pass:** ≥ +2¢/share at 4¢ cost with t ≥ 2 in November (between slots,
    bucket V, main exit), and again in December on its own.
- **Results (November, run once after the commit above):**
  - **:00/:30 slots give no events.** There the AMeDAS reading *is* the
    METAR, so it never shows anything above the reports.
  - **Main — between slots, bucket V, sold at the next report's observation
    minute:**
    - 14 trades on 12 days; YES mid in, median 38¢.
    - **+5.7¢ at the mid (t +2.51), +1.7¢ after a 4¢ round trip (t +0.76)**,
      −0.3¢ after 6¢.
    - **Fails the bar** (+2¢ with t ≥ 2 at 4¢).
  - Beside, bucket V:
    - sold at obs + 3 min: +6.8¢ mid / +2.8¢ at 4¢ (t +1.00);
    - sold at entry + 10 min: +4.2¢ / +0.2¢.
  - **Bucket V+1:** 34 trades; +2.2¢ at the mid and **−1.8¢ after 4¢
    (t −1.41)**, the main exit. Negative at every exit after costs.
- **What it means:**
  - The price of the bucket the new reading is in does keep drifting up for
    the minutes after AMeDAS publishes, ~5–7¢ at the mid. The owner's
    intuition is right in direction.
  - But the move is about the size of one round trip across the spread.
  - The trade comes **~14 times a month**. Even at +1.7¢ on 50 shares that is
    ~$12 a month, before any doubt about fills in a thin book.
  - Passing would need a cheaper entry (resting orders, not taking). That is a
    different test, needing order-book data, and none was run. December was
    not fetched, as registered.
- **Status:** rejected (fails the pre-registered bar; real but too small after
  costs).

### R-2026-12-20a · Tokyo: is a dead bucket still mispriced after AMeDAS Haneda? — pre-registered, results at the end
- **Owner (20.12):** "check whether a mispriced price remains in Tokyo after
  AMeDAS". Follows R-2026-12-19b. The owner allowed www.data.jma.go.jp
  (JMA's past data) for the November history.
- **Data:**
  - Haneda AMeDAS 10-minute temperatures (block 0371) for November, 4,319
    readings, script `57_ fetch`.
  - RJTT METARs with aviationweather receipt (`54_`'s metar_rcpt).
  - Tokyo minute mids from `04_` (253 buckets, 3–25.11, 23 days).
- **Stage 1 — accuracy (no prices), done first:**
  - **The METAR is the AMeDAS reading at the same minute, rounded half up, in
    1,345 of 1,345 November reports.** It is the same sensor. The median
    METAR − AMeDAS is +0.10 °C, which is only the rounding.
  - The day's METAR max equals the rounded 10-minute max on 22 of 27 days. On
    the other days the 10-minute series peaks at :10/:20/:40/:50, between the
    METARs (:00 and :30), and that peak never reaches a report.
  - AMeDAS's :00/:30 slots (out at +6.8 min) are no faster than the METAR
    itself (tgftp +5.9, aviationweather +7.6, R-2026-12-19b). **The only lead
    is the four in-between slots.**
- **Stage 2 rule (fixed before any price was read):**
  - A bucket "T°C" dies once the METAR max reaches T+1, i.e. a reading of
    T+0.5.
  - Trigger: the day's running AMeDAS max ≥ T + 0.5 + m, with no offset (the
    first draft's "median offset" was dropped after stage 1). Margin
    **m = 0.5 °C main**; m = 0 and 1.0 beside it.
  - Entry at slot + 8 min, only while YES mid ≥ 5¢ and before the killing
    METAR's receipt. Buy NO at the minute's mid.
  - Scored at mid + 2¢ and mid + 3¢; one entry per bucket; t clustered by day.
  - **Pass:** ≥ +2¢/share at mid + 3¢ with t ≥ 2 in November, and again in
    December on its own. December is fetched only if November passes.
- **Results (stage 2, November, run once after the commit above):**
  - **m = 0.5 (main): 0 entries.** By the time AMeDAS showed T+1.0, the
    bucket's YES was already < 5¢ or the METAR was out, on every one of the
    23 days. **m = 1.0: 0 entries.**
  - **m = 0:** 13 entries on 10 days. YES mid at entry: median 18.5¢. NO won
    9 of 13. Result: −3.6¢ at the mid, **−6.6¢ at mid + 3¢ (t −0.55)**.
    - The 4 losses are 10-minute peaks between reports that no METAR caught
      (the "selection on noise" of R-2026-12-17b, here on a sampling gap).
    - The median time to the killing METAR's receipt was 20 min.
  - **Fails the bar.** December was not fetched, as registered.
- **Where the price goes** (`57_ timing`; descriptive only, selected on buckets
  that died; YES ≥ 5¢ 15 min before the reading's publication; 24 cases):
  - **At :00/:30 (8 cases):** YES fell below 5¢ **4.6–10.6 min before** AMeDAS
    published, i.e. ~1–2 min after the observation.
    - aviationweather received the METAR ~1–2 min after AMeDAS.
    - Someone has Haneda's reading about a minute after it is taken (group 1
      of R-2026-12-19a).
  - **At :10/:20/:40/:50 (16 cases):**
    - The YES median was ~30¢ fifteen minutes before publication and **~7¢ at
      publication**.
    - 5 of 16 were already below 5¢ before publication.
    - The ones still priced at publication (26–50¢) were readings just over
      T+0.5 with the next report 13–44 min away. These were genuinely
      uncertain, and the m = 0 rule shows they don't pay.
- **What it means:**
  - **Nothing is left in Tokyo after AMeDAS.** The market moves at the same
    moment as JMA's publication or before it.
  - The minute-7 traders of R-2026-12-19b take the last of it; others have the
    reading earlier.
  - **A side fact worth keeping:** RJTT's METAR *is* AMeDAS Haneda rounded. The
    10-minute series between reports is the settlement sensor itself, so it
    could serve as a brake (no YES on a bucket AMeDAS already shows dead).
    Nothing was built.
- **Status:** rejected (pre-registered stage 2 fails in November).

### R-2026-12-19c · Real track, two new weeks (5–18.12): every idea written down beforehand failed, and the loss is now larger than luck
- **Owner (19.12):** analyse the Real track CSV and say whether there is
  something here once the factors are put together: not every city is alike,
  we don't need all of them, the actual hour of the alert, the confidence, etc.
- **Data:** the owner's Real track CSV of 19.12:
  - 484 buys, 474 settled, event dates 22.11–18.12, 385 city-days;
  - all are NO buys, 483 α and 1 β.
  - **Before** = event dates < 5.12, the dates R-2026-12-04a saw (277).
    **After** = 5–18.12 (197), dates nothing had been fitted on.
  - Every buy *after* came at 08:00–16:00 local, i.e. the current setup with the
    08:00 start.
  - Script `56_` (reuses `47_`): P&L per share at the price paid, t clustered
    by city-day.
- **Overall:**

  | period | n | bot said | won | price said | P&L/share | t | 5 shares |
  |---|---|---|---|---|---|---|---|
  | before | 277 | 94% | 64% | 68.0¢ | −4.4¢ | −1.72 | −$61.19 |
  | after | 197 | 94% | **58%** | 67.8¢ | **−9.4¢** | **−3.19** | −$92.50 |
  | all | 474 | 94% | 61% | 67.9¢ | −6.5¢ | −3.35 | −$153.69 |

  - **At the mid** (without the spread): before −1.9¢, after −6.3¢, all −3.7¢.
    The mean half-spread is 2.8¢. **So it is not only the spread: the buys
    are wrong more often than the price says.**
  - **Market-is-right simulation, after:** 90% of 20,000 worlds fall between
    −$47.50 and +$47.50, and the real result is −$92.50. So this is **worse
    than luck**.
  - In R-2026-12-04a the total was inside that band.
- **What was written down before the "after" dates existed, scored on them:**
  - **95–96% (R-2026-12-04b):** +1.2¢ before → **−12.0¢ after** (n 58, t −1.98).
  - **The eight cities to watch** (Munich, Busan, Qingdao, Chengdu, Wellington,
    Taipei, Milan, São Paulo): −11.6¢ after, against **−8.7¢ (t −2.50) for
    all the other cities**. Dropping them leaves a loss.
  - **R-2026-12-04a's three best cities** (Lucknow, Wuhan, Helsinki): −5.3¢
    after.
  - **"Regular bot did not already hold":** −5.5¢ after, still negative (held
    −10.9¢).
  - **City persistence:**
    - the correlation of city P&L before → after is +0.10 (+0.07 and +0.11 in
      R-2026-12-04a);
    - cities positive before made −3.7¢ after; cities ≤ 0 before made −13.1¢.
  - **The physical city groups** (Forecaster and Adama, R-2026-12-01b, written
    for the morning-model question and used here as a split made on physical
    grounds):
    - "autumn A": −0.1¢ → −9.9¢ (t −2.72);
    - "decouples": −5.8¢ → −8.4¢;
    - neither list: −12.3¢ → −9.1¢.
- **The owner's cuts, before / after:**
  - **Confidence:**
    - 91–92%: −9.6 / −5.5¢;
    - 93–94%: −4.3 / −13.0¢;
    - 95–96%: +1.2 / −12.0¢;
    - 97–99%: −2.3 / −6.8¢.

    No level is positive in both periods, and the rate does not rise with
    confidence.
  - **Local hour:**
    - **08:00–08:59: −6.6 / −13.5¢ (n 107 after, t −3.06).** The first hour
      collects the buckets that qualified overnight, and it is the worst.
    - 09: −11.8 / −0.4¢;
    - 10–11: −4.2 / −1.4¢;
    - 12+: +2.7 (n 8) / −14.5¢.
    - 09–11 is the least bad but not positive in either period.
  - **Price paid:**
    - 0–60¢: +5.8 / −5.7¢;
    - 60–70¢: −20.1 / −4.2¢;
    - 70–80¢: −3.1 / −15.3¢;
    - 80¢+: +19.3 (n 12) / −3.5¢ (n 13).

    The bands swap places between periods.
  - **Spread:** 0–3¢ −0.8 / +13.9¢ (n 6); 3–6¢ −6.3 / −11.9¢; 6¢+ −2.6 / −8.9¢.
  - **Confidence × hour, after:** 95%+ at 09–11 local is +4.5¢ (n 28,
    t +0.58), the one positive cell of six. It was found after looking, and
    it is tiny.
  - **Single cities:** the after-period's best (Tokyo +26¢ n 5, Karachi +20¢
    n 6, Busan +10¢ n 6) include Busan, the before-period's worst (−31¢). Its
    best (Lucknow +22¢, Wuhan +18¢) turned negative.
- **The opposite trade** (buy YES at 1 − NO bid on the same alerts): −0.7¢
  before, +3.3¢ after (t +1.11), +1.0¢ overall (t +0.50). Not an edge either;
  the spread takes what the bot's error gives.
- **The Challenger's Windy-brake test** (R-2026-12-17c, "the owner's buys vs
  the station ~9 min earlier") was **not run**:
  - Windy keeps 7 days, so only 26 buys qualify (12–18.12), 13 of them lost:
    far too few.
  - Most buys are at 08:00 local, when a station's reading says little about
    the afternoon's maximum.
- **Decision:** there is no combination here.
  - The bot's ≥ 91% is a ~60% event that the market prices at ~68%. The more
    the bot disagrees with the price, the more often the price is right
    (R-2026-12-04a's edge cut).
  - Following the Real track's alerts with money loses. **The owner should not
    trade them.**
  - Whether to keep the track running as a free measurement or turn its alerts
    off was the owner's call. **Owner (19.12): keep the alerts running, as a
    measurement.** Nothing was changed in the bot.
  - The shadow forward check (R-2026-12-04b) is left as registered, judged
    once at ≥ 500 buys. This file's 95–96% after the cut (−12.0¢, n 58) is
    reported here only.
- **Status:** rejected (Real track as anything to trade, again, now on fresh
  dates).

### R-2026-12-19b · Two candidate fast sources measured live — NOAA's raw files are not the fast traders' feed; Tokyo's traders follow JMA's 10-minute AMeDAS
- **Owner (19.12, "מאשר"):** measure the two candidates from R-2026-12-19a in
  real time. The owner allowed both hosts.
- **Data:** 19.12.2026, 04:41–06:30 UTC, one window of 70 minutes (script `55_`).
  - (a) **NOAA tgftp:** all 48 settlement ICAOs, `stations/<ICAO>.TXT`, polled
    every 90 s. The file's `Last-Modified` is the server's update time, so the
    poll interval does not limit the measurement.
    - 132 reports; 131 matched to aviationweather's `receiptTime` for the same
      report.
  - (b) **JMA AMeDAS:** `latest_time.txt` polled every 20 s. Its
    `Last-Modified` is the publication time of each 10-minute slot (8 slots).
  - Offline: the November informed trades from `54_` (R-2026-12-19a).
- **(a) tgftp against aviationweather, minutes after the observation:**
  - **Never slower.** At 24 of 48 stations it is faster by ≥ 0.5 min; at the
    other 24 the two are equal within ±0.2 min. All reports: median tgftp
    +4.37, aviationweather +5.18.
  - **US (12 fields):** tgftp +2.65–2.83, aviationweather +3.20–4.53, so tgftp is
    ~0.5–1.9 min faster.
  - **Larger gaps:**
    - LTAC +5.3 vs +12.1;
    - RPLL +4.3 vs +8.2;
    - LFPB +2.2 vs +6.1;
    - LTFM +5.3 vs +8.0;
    - EDDM +3.5 vs +6.1;
    - EFHK +1.5 vs +3.9;
    - UUWW +4.4 vs +6.2;
    - RJTT +5.9 vs +7.6.
  - **Equal:** China (all 8 at +6.0–6.3), Korea, India, Singapore, Wellington,
    Buenos Aires, Tel Aviv, Warsaw, Amsterdam and Jeddah.
  - **OPKC and SBGR come out ~4–5 min *before* their nominal time** on both
    sources. A report stamped hh:00 is issued at about hh:55.
- **The fast wallets beat tgftp too.** For each group-1 wallet × city with ≥ 5
  November trades, the median lag after O, against today's tgftp time for that
  station:

  | wallet | city | lag after O (min) | tgftp time (min) |
  |---|---|---|---|
  | 0x9FB0 | Guangzhou, Beijing, Qingdao, Chongqing | 0.36–0.52 | 6.05–6.33 |
  | HighTempTation | Moscow | 0.40 | 4.40 |
  | HighTempTation | Lucknow | 0.17 | 4.62 |
  | HighTempTation | Istanbul | 1.22 | 5.31 |
  | HighTempTation | Kuala Lumpur | 3.52 | 8.18 |
  | HighTempTation | Buenos Aires | 1.75 | 4.09 |
  | HighTempTation | Singapore | 0.85 | 1.60 |
  | HighTempTation | Tel Aviv | 0.75 | 2.44 |
  | Weatherstappen | Munich | 1.07 | 3.53 |
  | Weatherstappen | Milan | 0.60 | 5.37 |
  | Bassss83 | Tel Aviv | 0.85 | 2.44 |
  | 0x1315 | Warsaw | 1.10 | 2.25 |

  - Karachi is the only exception, because its report is out before O.
  - **tgftp is not their source.** They act 1–6 min before any public global
    copy of the report exists. In China they act within half a minute of the
    nominal time.
  - That points to a feed at the origin: a national or aviation real-time feed,
    or the airport's own automatic station. It is not identified, and finding
    it would mean guessing country by country.
- **(b) AMeDAS:**
  - Each 10-minute slot is published **+6.58 to +6.98 min** after its time
    (median 6.77; 8 slots, 14:00–15:20 JST). Same minute as the HKO file in
    R-2026-12-17a.
  - JMA has an AMeDAS station **at the airport: 44166 羽田 (Haneda)**, 6 m,
    with temperature. Tokyo settles on RJTT.
  - **Tokyo's informed trades in November, position within the 10-minute
    cycle:**
    - **sisan33:** 31 of 34 trades fall at 6.6–9.9 min, against ~12 expected if
      timing were random (binomial p ≈ 5 × 10⁻¹²).
    - **Cb94C437…:** 20 of 34 (p ≈ 0.003).
    - **0x8888B:** 13 of 29 (p ≈ 0.15, not distinct).
    - **goshopping:** spread through the cycle.
  - **At least one Tokyo bot trades within ~0–3 min of AMeDAS's publication.**
    The minute is identified; that sisan33 reads Haneda is very likely but not
    proven.
- **What it means for us:**
  - The global feeds (aviationweather, tgftp) all arrive after the fast wallets
    have already traded. Moving the bot to tgftp would gain 0.5–2 min in the
    US and Europe and still be last.
  - AMeDAS is free and public, and is already traded within minutes, as
    Hong Kong was (R-2026-12-17a).
  - **No change proposed.**
- **Caveats:**
  - One 70-minute window at one time of day: Asian afternoon, European early
    morning, US night.
  - 2–5 reports per station.
  - The wallets' lags are from November; the source times are from 19.12.
    China's tgftp time (+6.3) matches its November aviationweather time
    (+5.7–6.4), so the comparison is fair there.
  - `receiptTime` may come before aviationweather's API actually serves the
    report, which would only widen the gap.
- **Not done, free if wanted:**
  - Does AMeDAS Haneda's 10-minute temperature track RJTT's METAR (stage 1)?
  - Is a dead bucket in Tokyo still mispriced after AMeDAS publishes (stage 2,
    as `51_` did for HK)?
  - This needs Haneda's November 10-minute history from JMA's past-data pages.
- **Status:** closed. tgftp is ruled out as the fast feed. AMeDAS is identified
  as the Tokyo traders' clock; it is not an edge for us as measured.

### R-2026-12-19a · Who moves the price before the report — two kinds of fast traders, by their clocks
- **Owner (18.12):** "other users see the information before everyone — they
  move the market before the official report. Where do they see it?"
- **Data:** November 2–26, offline (script `54_`):
  - 6,502 dead-bucket events in 48 cities;
  - every taker trade toward the bucket's death (YES sold or NO bought at an
    implied YES ≥ 5¢) in [O − 60 min, R + 2 min];
  - O = the killing report's observation time; R = aviationweather's receipt;
  - **21,352 trades, $388,807**;
  - in the US also the first minute the ASOS *reported* (5-min mean)
    temperature crossed the bucket's top.
- **Almost nothing happens after R** (0% of $ in every city). Before O, by city:
  - Chongqing 92%, Tokyo 98%, Chengdu 100%, Seoul 99%, Amsterdam 100%, Taipei
    97%, Cape Town 97%;
  - but Karachi 11%, Lucknow 12%, Istanbul 23% and Tel Aviv 30%: there most
    informed $ comes between O and R.
- **Group 1 — they have the METAR ~1 min after observation, while aviationweather
  has it 3.4–6.1 min after.** Same events, median lag after O:

  | wallet | lag after O (min) | cities |
  |---|---|---|
  | 0x9FB0c41f | 0.47 (p10 0.32, p90 0.57) | Chinese cities |
  | Weatherstappen | 1.07 (p90 1.27) | Munich, Milan, Istanbul |
  | HighTempTation | 1.22 | Moscow, Cape Town, Wellington, KL |
  | Bassss83 | 1.30 | |
  | 0x1315… | 1.35 | |
  | 0x4536… | 1.89 | Karachi, São Paulo, Madrid, Tel Aviv |

  - That is an automated feed of the report itself, faster than aviationweather.
    Candidates, not yet checked: NOAA's raw-text server (tgftp; refused by these
    sessions' proxy), national aviation-met feeds, paid aviation-data APIs.
    → **tgftp measured in R-2026-12-19b: the wallets are faster than it too.**
- **Group 2 — they trade 5–35 min before the observation, so they read a live
  sensor or a national 10-minute feed:**
  - 241532532432 (0xce0b1054): 357 trades, median 35 min before O, 99% before O.
    London, Wellington, Singapore, São Paulo, and the US. **In the US its
    median is 3.2 min after the ASOS reported value crosses.**
  - chuhe6886: −24.8 min, Chengdu, Wuhan, Beijing, Shenzhen.
  - polichsehyun: −5.3 min, UTC minute mod 10 mostly 8–9.
  - Bakuskyvs: −6.5 min, minute 8.
  - 0x8888B: −2.8 min, Tokyo ×29, minutes 7 and 9; JMA's 10-minute AMeDAS is
    the likely source, not checked. → **Checked in R-2026-12-19b:** AMeDAS
    publishes at +6.8 min; sisan33's Tokyo trades cluster just after it.
  - **US, all informed trades before O:** relative to the ASOS reported
    crossing, the trades per minute are ~50–90 at baseline, then **245 at
    +2 min, 170 at +3 and 104 at +4**. This confirms R-2026-12-16b: the
    per-minute ASOS value is read about 2–4 min after it crosses.
- **Group 3** (R-2026-11-27g): the model-run bot (WrongBy1Degree), which buys
  within a minute of each ECMWF run, a day ahead.
- **What it means:** no secret information. Bots read public or professional
  feeds seconds to minutes ahead and enter automatically. To compete, we would
  need such a feed, measured, plus automated entry.
- **Next (owner's call), free:** measure two candidate sources' delay
  live, as was done for HKO (R-2026-12-17a). Each needs the owner to allow a
  host.
  - (a) NOAA tgftp raw METARs against aviationweather. Is it the ~1-min
    report?
  - (b) JMA AMeDAS 10-minute data for Tokyo. Does it publish at minute 7–9?
- **Status:** closed by R-2026-12-19b. tgftp is not the fast feed; AMeDAS is the
  Tokyo clock. Group 1's real source is not identified.

### R-2026-12-17c · A Windy watch-list per settlement airport (the whole team) — a brake, not a trigger
- **Owner (17.12):** list, for each Polymarket airport, the nearest Windy
  stations in a setting like the field's (not in a dense city); "activate all
  our experts".
- **Data:**
  - Windy Stations open-data API, with the owner's key (host allowed 17.12).
    It serves only stations published under an open licence, with 7 days of
    history.
  - Catalogue: 16,130 public stations.
  - Within 25 km of the 48 fields: 429. Within 15 km: 156, of which only 48 sent
    data in 7 days. In the 15–25 km ring, 68 are online.
  - Each station scored against the field's routine METAR at the same minute
    (script `53_`).
- **Result:** the list is `research/windy-watchlist-2026-12-17.md`.
  - **Tier A (day sd ≤ 0.5 °C):** Helsinki Jupperinranta 0.39; Amsterdam
    Holendrecht, Ter Aar, Broekermeer 0.43–0.45; Warsaw DataLogger 0.48.
  - **Tier B:** Seattle Des Moines 0.58, NYC Astoria 0.59, Austin Pecan
    Springs 0.58, Dallas scwdallas 0.51 (a roof), Chicago Wheaton 0.68, Miami
    Galloway 0.71, Milan Solbiate 0.79, Wellington Petone 0.84, Tokyo JQ1YUX
    0.88, Madrid Rivas 0.88, **Buenos Aires wh2900 (the owner's Monte Grande
    station) 0.89, offset −0.5 °C by day**.
  - **None usable:** Cape Town, San Francisco, Los Angeles, Tel Aviv, Taipei,
    Manila, Singapore, Denver, Paris, London, Atlanta.
  - **No public station:** most Chinese cities, Jeddah, Busan, São Paulo,
    Moscow, Lucknow and others.
- **The team:**
  - **Adama** picked by terrain. Flagged roofs (agl ≥ 15–100 m), impossible
    metadata (agl 625/710 = the elevation typed twice; dz +413), seaward and
    hill sites. Said what site to look for at each field without a station.
  - **Forecaster:** a nearby station gives no lead on a heating day, only
    noise. It can warn ahead of an *upwind* front or sea breeze: 15–20 min over
    12 km for a front, 50–100 min for a sea-breeze front. December numbers are
    winter lows.
  - **Referee:** all 48 ICAOs match the current rules (EGLC, KDEN; Hong Kong
    HKO left out). Toronto's METAR has no T-group either. 12 stations report
    whole °C. 12 have agl copied from elevation. Exclude the four airport
    mirrors by name.
  - **Mr. Mispar:**
    - 7 days ≈ 40 independent readings per station, so the sd is known to
      ± ~22%. Tiers are stable; the order within a tier is not (EHAM top 3
      would need ~160 days).
    - Whole-°C METARs add ~0.083 to the variance: true sd ≈ √(sd² − 0.083).
    - As a trigger, no rule fixed the selection-on-noise problem (single
      reading 60% won, 3-in-a-row 46%, 30-min mean 48%, anchored 68%; all CIs
      overlap, far below the 89% of the field's own sensor). Proving +5¢ at a
      0.75 price needs ~500 trades.
  - **Trader:** not tradable as a trigger: 10–20 min behind the field's sensor,
    thin books, someone already at ~3.5 min. Use as a **brake**: no YES on a
    bucket the station shows ≥ 1 °C past; skip or halve a city-day where the
    station leaves its usual offset. Risk caps per city-day, weather system and
    day.
  - **Challenger:** "needs a test first".
    - As a trading aid it already fails on the evidence; it can hurt by adding
      false confidence.
    - Hand it over only as a brake, with a "not a buy signal" header, and only
      after a second week confirms each station.
    - Cheapest test: the owner's own Real track buys vs the station ~9 min
      earlier.
- **Decision:** delivered as a watch-list with that header; nothing built, no
  bot change.
- **Next:**
  - (1) The owner said yes (17.12) to a weekly re-check.
    - It is a scheduled task, "Windy watch-list weekly re-check": Thursdays
      11:43 Israel time, from 24.12.2026 to about 14.1.2027.
    - It runs `53_ recheck` with the week-1 offsets fixed
      (`research/windy-watchlist-2026-12-17.json`).
    - **It needs the key saved as a network secret for stations.windy.com.**
      The secure form could not open on the owner's phone. Without the key, the
      run reports that and stops.
  - (2) Upload a fresh Real track CSV for the Challenger's test. → The CSV
    came on 19.12. The test could cover only 26 buys (Windy keeps 7 days), so
    it was not run (R-2026-12-19c).
- **Weekly re-checks:** (one line per run)
- **Status:** open (list delivered; validation pending).

### R-2026-12-17b · Private weather stations near the airport — accurate (stage 1 passes) but no money (stage 2 fails); pre-registered, results at the end
- **Owner's idea (17.12, screenshot from Windy):** a home station (WH2900, Monte
  Grande, a few km from Ezeiza) read 32 °C "6 m ago", while SAEZ's METAR (31 °C)
  was 50 min old. Can a nearby private station tell us the airport has passed
  a bucket's top before the official report, so we buy NO in time? "This is an
  example — find more."
- **Where would it matter (`35_` re-run, 2–26 Nov):** share of a dying bucket's
  price still there 1 min before the killing report.
  - **The price waits for the report in Buenos Aires (84%)**, as in London 85,
    Munich 91, Dallas 91, Seattle 81, San Francisco 82, Los Angeles 83, NYC 78,
    Warsaw 82, Manila 100, Madrid 97, Tel Aviv 97, …
  - It does *not* wait in Panama 17, São Paulo 26, Amsterdam 29, Taipei 33,
    Jeddah 33 and Tokyo 40: someone there already has something faster.
- **Source with history (free, lawful):** NOAA MADIS public mesonet.
  - Hourly netCDF, ~33 MB per hour worldwide. Mostly CWOP/APRS home stations,
    plus MesoWest and state networks.
  - MADIS receives the reports a median 6 min after observation (p90 17).
    Live CWOP stations also send over APRS within seconds.
  - **Within 15 km (one hour, 17.12 12 UTC):**
    - many at the US fields, e.g. SEA 2.1 km (12 a hour), LAX 2.6 (10), DAL
      1.8/2.8, AUS 1.0, MIA 2.9, LGA 4.1 (12), ATL 3.9;
    - abroad: London 3.8 km, Warsaw 4.2, Amsterdam 2.0, Manila 2.6,
      Wellington 1.6;
    - **none at SAEZ** (the Monte Grande station is on Windy/Weather
      Underground, not in MADIS), nor at most Asian fields.
  - MADIS's text-dump service returned no data to boxed requests, so the
    netCDF files are used.
- **Stage 1 — accuracy (fixed now):**
  - US fields, 22–27.11, 11:00–17:00 local, stations ≤ 10 km, QC not bad.
  - Each reading minus the airport's one-minute ASOS at the same minute (°C);
    per station, the median offset and the residual sd.
  - **Pass:** at ≥ 3 airports, the best station has **sd ≤ 0.6 °C** and **≥ 4
    readings an hour**.
- **Stage 2 — trading, only if stage 1 passes (fixed now):**
  - **Data:** the stage-1 station per airport, 2.11–8.12, excluding 22–27.11.
  - **Reading:** Tc = reading − its stage-1 offset.
  - **Trigger:** for each bucket (top `hi`, °F), the first reading with
    Tc > hi + m, where m = max(1, ceil(2 × sd in °F)). The routine reports so far
    must still allow the bucket, YES ≥ 2¢, 06:00–24:00 local.
  - **Entry:** NO at the YES mid at
    - MADIS receipt + 1 min (conservative), and
    - observation + 2 min (as over APRS).
  - **Outcome:** dead by the day's routine max.
  - **Pass:** positive at the conservative entry, clustered t > 2 by city-day.
  - Buenos Aires itself can only be tested with the Monte Grande station's own
    history (Weather Underground/Windy), which needs the owner.
- **RESULTS (17.12, `52_ screen` / `trade`; 296 hourly files, 2.11–8.12, 16–24 UTC):**
  - **Stage 1 — accuracy: PASSES (7 airports).**
    - Best station per field, after its median offset:

      | field | station | distance | reports/h | sd |
      |---|---|---|---|---|
      | ATL | F6303 | 3.9 km | 5.9 | 0.41 °C |
      | LAX | 958SE | 5.0 km | 5.0 | 0.48 °C |
      | LGA | F1633 | 6.6 km | 10.1 | 0.52 °C |
      | MIA | 1801W | 8.4 km | 5.2 | 0.53 °C |
      | ORD | F7086 | 6.3 km | 11.7 | 0.39 °C |
      | SEA | G7501 | 3.3 km | 8.5 | 0.41 °C |
      | SFO | AU221 | 6.2 km | 9.9 | 0.53 °C |

    - DAL, AUS and HOU: too few reports; DEN: no station within 10 km.
    - The truth itself is whole °F, and so are most APRS stations (offsets
      of ±0.55 °C are 1 °F steps).
  - **Stage 2 — trading: FAILS.**
    - With m = 2 °F at every field: **87 trades on 61 city-days, 74.7% died,
      NO priced 0.750 → −0.3¢/share (t −0.08)** at MADIS receipt + 1 min.
    - Halves: +4.6 / −4.6¢.
    - At obs + 2 min (APRS-like): −0.7¢.
    - Secondary m = 1 °F (not the bar): 174 trades, −1.9¢ (t −0.76).
    - Per field (m = 2): LGA +12.5¢ (n 16), SFO +8.3 (16), ATL −1.1 (27),
      ORD −7.9 (8), SEA −14.1 (19). No field is evidence.
  - **Why accurate is not enough.** The airport's own sensor, under the same
    kind of rule, makes the bucket die 89% of the time at a 0.76–0.79 NO price
    (R-2026-11-29i, R-2026-12-10a). The station proxy manages only 75% at 0.75:
    - **The first crossing picks the moments when the station's error is
      high.** A ±0.4–0.5 °C residual is small on average but decisive at the
      margin.
    - The market's price at that moment already says ~75%.
  - **The edge lives in the settlement instrument itself**, not in a good
    neighbour.
- **Decision:** closed for proxy stations.
  - Not worth the owner's time to fetch the Monte Grande station's history
    (Weather Underground / Windy). It is a consumer station (WH2900) ~5–10 km
    away. The best stations here were similar or better, and made nothing.
  - The only remaining value is the airport's own reading live.
- **Windy as a source outside the US (owner, 17.12; checked from search results
  only — stations.windy.com and community.windy.com are not allowed in these
  sessions):**
  - Windy Stations API v2 has "open data stations" endpoints, e.g.
    `stations.windy.com/api/v2/opendata/station/{id}/observation`.
  - It needs a key from a (free) Windy account: stations.windy.com/stations →
    "show key", sent as `windy-api-key`.
  - **History is only the last 7 days**; Windy staff cut it from 30 because of
    load.
  - A list or radius endpoint is not confirmed. Windy staff told a developer
    they do not offer a station API for apps. Commercial or trading use is
    unclear, so ask Windy before any automated use.
  - Its stations are the same kind of consumer stations that made nothing in
    the US test above. Its METAR/WMO layers are not faster than aviationweather.
  - A Buenos Aires test would need the owner's key and weekly pulls of the
    7-day history for ~4 weeks. Prior: negative. Not started.
- **Status:** rejected (stage 1 passed, stage 2 failed).

### R-2026-12-17a · Hong Kong: HKO's 10-minute open data — the market already trades on it
- **Question:** R-2026-12-16b named one free candidate. Hong Kong settles on the
  HKO headquarters station, and HKO publishes open data for it (the owner
  allowed data.weather.gov.hk on 17.12):
  - `latest_1min_temperature.csv`;
  - `latest_since_midnight_maxmin.csv`, the max since midnight in 0.1 °C.

  Is this faster than the market?
- **Delay (`51_hko_poll.sh`, polled every 30 s, 17.12 16:50–17:30 HKT):** each
  10-minute value appears **7.7–8.6 min after its time** (5 of 5 updates). So it
  is published at about minute 8 of each 10-minute cycle.
- **When the Hong Kong price collapses (`51_hk_price_timing.py`, November minute
  mids; dead buckets, YES ≥ 20¢ → < 5¢ within 30 min, 06–20 HKT):**
  - 17 collapses on 14 days;
  - by minute of the 10-minute cycle: **7–9: 12; 3–5: 5; 0, 1, 2 and 6: none**;
  - all 10 residues equally likely would leave 4 of them empty with probability
    ≈ 0.0002;
  - **so the market reprices when HKO's file appears (minute 7–9)**;
  - 5 of 17 at minute 3–5 suggest someone sees some of the data ~4 min sooner.
    HKO's own site or app is a guess; not checked.
- **Decision:** closed. The free feed is already what the Hong Kong market
  trades on, at publication. An edge would be a pure race measured in seconds,
  against traders already there, on one thin market a day.
  - Hong Kong's settlement reading (R-2026-11-28 / §1 item 9) is unaffected.
- **Status:** rejected (no lead).

### R-2026-12-16b · A faster source exists — the ASOS voice (whole °C, every minute) — but someone trades it at ~3.5 min, and polling it means tying up a pilots' line
- **Question (owner, 16.12: "keep looking for faster sources"):** is there a
  live source of the airport's own reading, faster than the METAR?
- **The source:**
  - Every US ASOS speaks its current observation by **telephone dial-in** (and
    at some fields on VHF), **updated every minute**. Temperature is in whole °C.
  - Our 11 fields have towers and an ATIS, which is hourly; they probably have
    no separate ASOS radio broadcast (not checked).
  - LiveATC carries some ASOS/AWOS audio, but its terms forbid third-party
    reuse.
  - Hong Kong: HKO publishes 1-minute mean temperatures and the max since
    midnight as open data, **every 10 minutes** (data.gov.hk). Not tested; the
    host is not allowed in these sessions.
- **Does whole-°C resolution kill the edge? No — but it is smaller.**
  - Method: IEM's one-minute files were rewritten as what the voice reading
    proves (scripts in `50_asos_voice/`). `34_` and `48_ report` then ran
    unchanged, at the YES mid, t clustered by city-day.
  - The manager's first pass rounded the one-minute value (Nov margin 0:
    +11.9¢ at +5 min, t 7.05). **The Challenger showed it fires ~2 min early.**
    The reported temperature is the **5-minute mean**: rounded, it equals the
    routine METAR's °F in 99.9% of 6,440 November reports, against 90.5% for
    the best single minute.
  - **The faithful version** (`voice5.py exact`):

    | | +5 min mid |
    |---|---|
    | Nov, margin 0 | **+7.2¢ (t 4.53)** |
    | 27.11–8.12, margin 0 | +4.0¢ (t 1.29) |
    | 27.11–8.12, margin 1 (n 32, 93.8% died) | +7.4¢ (t 1.68) |

- **New: someone already trades the reported value (Challenger, `path2.py`).**
  - Lined up on the faithful crossing, the YES mid is flat to +2 min and
    falls 3–6¢ between +3 and +5, in both periods.
  - This happens at every minute of the 5-minute cycle. It also holds when the
    crossing is ≥ 12 min before the next report, so it is not a race to the
    report.
  - So someone reads ASOS's per-minute reported temperature about 3.5 min
    late, by phone or by some feed unknown to us.
  - Edge after paying 3¢ over the mid, margin 0 (`bylag.py`):

    | entry | +2 min | +3 min | +4 min | +5 min |
    |---|---|---|---|---|
    | Nov | +11.1¢ | +10.3¢ | +6.6¢ | +4.2¢ |
    | 27.11–8.12 | +8.5¢ (t 2.9) | +6.9¢ | +3.2¢ | +1.0¢ |

  - This corrects R-2026-12-10a's "nobody trades on the sensor". Nobody trades
    the raw one-minute value, but the *reported* value is traded.
- **Practical and ethical (the Challenger's estimate, not measured):**
  - Entering by +3 min needs an automated call to each field **every minute**
    through the warming hours, 30–60 s each. That keeps a pilots' safety line
    busy most of the afternoon; many fields have one line.
  - Roughly 5,000 call-minutes a day for ~13 crossings, at ~$27 of depth each
    (R-2026-11-29i): about $40 a day at best, close to the calling cost.
- **Decision:**
  - **Not pursued by phone.** Polling an aviation safety line every minute
    denies it to pilots. We do not do that, whatever the line count.
  - Recorded so that any *legitimate* live source of the ASOS 5-minute reported
    value is recognised at once, if one turns up (a licensed data feed, a
    receiver of a broadcast meant for the public). The value is real, the
    window is ~2–3 min, and someone already uses it.
  - Optional free check: the faithful simulation on 9–31.12 (margin 0, +2 min,
    3¢ over the mid, t > 2, ~150 crossings) once IEM's archive covers it.
- **Status:** parked (no acceptable live source); the Hong Kong 10-minute
  open data is the next free candidate.

### R-2026-12-16a · Aircraft temperatures near the airport — fails all three bars (pre-registered; results at the end)
- **Owner's idea (16.12):** aircraft taking off and landing measure the air
  temperature. Can those measurements tell the airport's 2 m reading before
  the METAR? Owner's questions: does engine heat bias them, and do they read
  colder with height? Nothing in this file had looked at aircraft data before
  (PIREPs only, as an unvalidated model input).
- **Sources checked (16.12):**
  - **Free ADS-B sites** (readsb, ADS-B Exchange, adsb.lol, adsb.fi,
    airplanes.live): ADS-B carries no temperature.
    - Their `oat`/`tat` is computed from Mach and TAS, and "the calculation is
      inhibited for mach < 0.395" (readsb README-json). So it is **empty at
      take-off and landing**.
    - Mode-S EHS BDS 4,4 (a real temperature) is answered by < 5% of aircraft
      and apparently not requested in the US. Derived from Mach and TAS it is
      ±~4 K per report at approach speed (Forecaster's arithmetic; Mirza et al.
      2.5 K near the surface).
  - **NOAA MADIS Aircraft Based Observations** (the aircraft's own temperature
    probe, 0.1 K steps; ACARS/AMDAR/TAMDAR):
    - real time is restricted by the airlines and **not available to commercial
      users** (acars_restrictions.shtml);
    - **WVSS-II aircraft** (Southwest, UPS) are public in real time;
    - **everything is public once 48 h old**, at
      madis-data.ncep.noaa.gov/madisPublic1/data/(archive/YYYY/MM/DD/)point/acars/netcdf/
      (hourly netCDF, reprocessed every ~10 min);
    - the owner allowed the host on 16.12.
    - One real-time hour (16 UTC, 16.12) held only WVSS reports: 1–5 aircraft
      near ATL, AUS, DAL, DEN, HOU and LAX, none at ORD, LGA, MIA, SEA or SFO.
- **Forecaster (physics, before any data):**
  - the probe sits ahead of the engines, so no engine heat in flight; on the
    ground, jet wash, the APU and pavement heat it, and those reports are flagged;
  - ram heating at approach is ~2.5 K and corrected;
  - at midday, 2 m is warmer than 30 / 100 / 300 m by ~1.3–2.5 / 2.2–3.6 /
    4.3–5.7 K, varying by ≥ ±0.6 K day to day (marine layer: sign flips);
  - air aloft warms after the ground, so it cannot lead the 2 m sensor;
  - expects 1–2 K scatter. Verdict: no; the cheap test is below.
- **Test (fixed now):**
  - **Data:** the public archive, local afternoons 2.11–8.12 (16–24 UTC); reports
    ≤ 10 km from the 11 US settlement airports, temperature not flagged bad;
    paired with IEM's one-minute ASOS of the same minute (whole °F). Script `49_`.
  - **Bar A — precision (needed by any use):** reports ≤ 150 m above the field;
    take each airport's median offset from the first half of the dates and
    remove it in the second half. Passes if the residual has **sd ≤ 0.5 °C and
    |median| ≤ 0.3 °C**. Also reported: by height band, raw and with +9.8 °C/km,
    by airport, WVSS vs the rest.
  - **Bar B — live (needed for trading):** the public real-time WVSS feed, polled
    every 10 min (`49_ live`). Passes if, at ≥ 3 airports, there are **≥ 2
    reports ≤ 150 m per hour** at midday and they appear **≤ 15 min** after the
    observation.
  - The idea goes further only if A and B both pass.
- **The owner's reframing (16.12, also before any comparison):** the aircraft
  reading need not equal the airport's. What matters is whether air measured a
  short distance away shows what the airport will read *later*. Bar A is
  therefore secondary; **Bar C** decides. The extraction was widened to 30 km and
  1,500 m and records the bearing from the field and the aircraft's wind.
  - **Bar C — lead (fixed now):**
    - **When:** each airport, every 10 min (*t*) from 11:00 to 16:00 local.
    - **Aircraft signal:** the median of T + 9.8 °C/km × height over the reports
      in (*t* − 20 min, *t*]; 150–1,500 m above the field, 3–30 km out, QC not
      bad.
    - **A:** that signal minus the ASOS reading at *t*, minus the airport's
      median A from the first half of the dates.
    - **Target:** the ASOS change over the next hour,
      T(*t* + 60) − T(*t*).
    - **Control:** the airport's own trend, T(*t*) − T(*t* − 30).
    - **Model:** second half of the dates, OLS of the target on A and the trend,
      t clustered by airport-day.
    - **Pass:** A's coefficient is positive with t ≥ 3, and the upwind subset is
      at least as strong as all reports. Upwind means the bearing from the
      field is within ±60° of the direction the aircraft's wind blows from.
  - **Physics to watch** (Forecaster / general): aircraft land and take off into
    the wind. Arrivals therefore sample air *downwind*, which has already
    passed. Departures climb out *upwind* but are ~1 km up by 10–15 km out.
  - Related, already measured: nearby **surface** stations lead the market by
    10–30 min (+6.7¢, t 0.98, not proven, R-2026-11-29f); upwind fronts 60–200
    km out are already priced (rejected, same entry). New here: the air
    measured aloft, close in, at a 1-hour horizon.
- **RESULTS (16.12; `49_ compare` / `lead` / `live`):**
  - **Data:** 296 hourly files, 2.11–8.12, 16–24 UTC, 524,577 reports within
    30 km and 1,500 m of the 11 fields.
  - **The owner's two questions, answered by the data** (135,460 reports ≤ 500 m
    and ≤ 10 km, each paired with the same minute's ASOS):
    - **Colder with height — yes.** Aircraft minus the 2 m sensor, median:
      0–50 m −0.9 °C; 50–150 m −1.7; 150–300 m −2.7; 300–500 m −4.3.
      Adding 9.8 °C/km leaves −0.8 / −0.7 / −0.6 / −0.4 °C: the dry-adiabatic
      lapse plus a warmer surface layer, as the Forecaster expected.
    - **Engine heat — not seen.** Aircraft read *cooler* than the ground
      sensor, never warmer. The lowest band (0–50 m, partly on the ground) is the
      noisiest (sd 2.67 °C).
  - **Bar A — precision: FAILS.**
    - Second half, ≤ 150 m, after each airport's first-half offset:
      **median +0.39 °C, sd 1.27 °C, only 35% within ±0.5 °C** (bar: sd ≤ 0.5 and
      |median| ≤ 0.3).
    - Raw sd by airport 1.07 (HOU) to 4.90 (LAX, marine layer).
    - WVSS reports (the real-time-public ones): sd 1.30, the same.
  - **Bar C — lead (the owner's version): FAILS as written.**
    - **The signal is real but tiny.** Second half, all reports: A
      +0.050 °C per °C, **t +4.26**. One sd of A (2.3 °C) moves the next hour's
      change by **+0.11 °C**; that change itself has an sd of 1.0 °C. R² goes
      from 0.057 to 0.070.
    - **Upwind (+0.030, t 3.25) is weaker than downwind (+0.041, t 4.98) and
      than all reports.** It is therefore not air that *arrives later*. It looks
      like a shared state of the boundary layer: when the air aloft is warm
      relative to the ground, the ground warms a little more in the next hour.
    - By airport (second half): positive at 10 of 11 (HOU t 6.3, SEA 3.5, MIA
      3.2); LAX −0.055.
    - First half (where the offsets were fitted): +0.082, t 5.95.
  - **Bar B — the public real-time feed: FAILS.**
    - Measured over 6 polls, 17:39–18:29 UTC on 16.12 (2.2 h of observation
      time); only WVSS aircraft appear.
    - **Delay from observation to first appearance: median 13.7 min** (p10 7.8,
      p90 18.8). The 10-min polling makes the true value 0–10 min less.
    - Passes ≤ 150 m per hour: DAL 3.2, DEN 2.8, ATL 1.4, HOU 1.4, AUS 0.9,
      LAX 0.5; **none at ORD, LGA, MIA, SEA, SFO**. Only 2 airports reach
      ≥ 2 an hour (bar: 3).
  - **Checked on the way:** MADIS lists "1-minute ASOS" only in a commented-out
    menu item, and the public point folder has no such dataset. So it is not a
    live source of the sensor that R-2026-12-10a needs.
- **Decision:** closed.
  - An aircraft reading near the field is 1–4 °C off the 2 m sensor, and
    varies ±1.3 °C after correction.
  - Its information about the next hour is ~0.1 °C and does not come from
    upwind.
  - The only free live part (WVSS) arrives ~10–14 min late, at 2 of 11
    airports often enough.
  - Nothing to build. Not sent to the Challenger: no bar passed, and the
    Forecaster's prior verdict matched.
- **Status:** rejected.

### R-2026-12-10a · The airport sensor's lead, out of sample (27.11–8.12) — passes the bar, smaller
- **Question:** does R-2026-11-29i's gap hold on dates it never saw? The owner
  approved this free check on 29.11; the rule and the bar were fixed then.
- **Data:**
  - 11 US cities, local days 27.11–8.12, 131 closed events, 1,441 buckets
    (1-minute YES mids, `04_`);
  - routine METARs with receiptTime (aviationweather);
  - IEM one-minute readings. **IEM has none for Austin, Dallas and Houston before
    2.12**; Los Angeles is partly missing on 4–6.12. Fewer crossings, no other
    effect on the rule.
  - Script `48_` fills the caches; `34_` ran **unchanged**; scored with
    `34_review/manager_robustness.py` and `48_ report` (t clustered by city-day).
- **Result — margin 1°F (the bar: +5 min mid, positive, t > 2): PASSES**

  | | Nov 2–25 (found) | 27.11–8.12 (out of sample) |
  |---|---|---|
  | crossings | 291 (12.1 a day) | 89 (8.1 a day; IEM gaps) |
  | bucket died | 89.3% | 89.9% |
  | +1 min mid | +13.0¢ (t 7.9) | **+10.5¢ (t 3.29)** |
  | **+5 min mid** | +10.7¢ (t 6.9) | **+6.9¢ (t 2.16)** |
  | +10 min mid | +6.7¢ (t 4.2) | +2.4¢ (t 0.82) |
  | +5 min, 3¢ paid over the mid | +7.7¢ (t 4.9) | +3.9¢ (t 1.22) |
  | halves (+5 min) | +10.0 / +11.4¢ | +8.4 (t 1.79) / +5.8¢ (t 1.37) |

  - Per city (+5 min): 8 of 11 positive; Seattle −11.1¢ (n 3), San Francisco
    −0.4¢, Atlanta −0.1¢.
  - Crossings ≥ 10 min before the next report: +7.0¢ (t 2.07).
  - The drop from November (−3.8¢ at +5 min) is not significant (t ≈ 1.1).
  - The window closes faster: by +10 min, 2.4¢ is left.
- **Margin 0°F:** +4.4¢ (t 1.56) at +1 min, +3.4¢ (t 1.21) at +5 min — positive
  but not significant (November +7.9¢, t 5.2).
- **Still nobody trades on the sensor:**
  - the sensor crossed a median **35 min** before the killing report;
  - the price fell a median 2.2 min after the observation;
  - in 57 of 58 dead-bucket events the market moved ≥ 5 min after the sensor
    (but see R-2026-12-16b: someone moves the price ~3.5 min after the
    *reported* 5-minute value crosses);
  - the YES mid 1 min after the crossing was still ≥ 5¢ in 58 of 58.
- **What it means:**
  - the gap is real out of sample — the only edge we have measured that held on
    new dates;
  - **after paying ~3¢ over the mid with a 5-minute delay it is +3.9¢ and no
    longer distinguishable from zero.** It needs a live one-minute feed and an
    automated entry within ~1–2 minutes;
  - books are thin (median $27 of NO taken in the first 2 min, R-2026-11-29i).
  - **No free live source of these readings is known** (R-29i/j).
- **Decision:** none — the owner's. A pass makes the case for *looking* at a paid
  live one-minute feed or an automated reader (cost, latency, terms), with the
  Challenger before any money or code.
- **Status:** open (passes out of sample; execution unsolved).

### R-2026-12-04b · "Why isn't 95–96% good enough?" — and a forward check written down now
- **Question (owner, 4.12):** the 95–96% band was positive in both periods of
  R-2026-12-04a — why not trade only that?
- **The numbers, together:**
  - live +1.9¢ (n 72, t +0.37); shadow 1–21.11 +5.1¢ (n 120, t +1.37);
  - combined by inverse variance: **+4.0¢, t ≈ 1.3** (from the two printed
    estimates; the dates do not overlap);
  - ≥ 95% (with 97–99%): ≈ +2.6¢, t ≈ 1.0.
- **Why that is not enough:**
  - **t 1.3:** a true zero edge gives this often (~1 in 5).
  - **Picked after looking:** it is the best of four bands. The band above it
    (97–99%, more confident) is negative in both (−2.3¢ / −0.4¢), so the rate
    does not rise with confidence — the pattern noise makes.
  - **The owner's frame:** the bot says 95%, it won 72–75%, the price said ~70%.
    The bot is ~20 points too high; the band beats the price by 2–5 points,
    about the size of the half-spread (§1 item 2).
  - **History:** in May–Nov positions *every* floor from 91 to 95 was positive
    in 4 of 4 quarters (+3.0¢, t 2.39, R-2026-11-21a). That evidence was
    stronger than this, and it failed live (§1 item 5).
- **Sample needed:** a NO near 70¢ has a per-share sd of ~0.44, so
  **+4¢ at t ≥ 2 needs ~500 buys** and +2¢ needs ~2,000. The band yields
  ~110 buys a month in the shadow study under the 08:00 gates: ~4–5 months.
- **Forward check (fixed now, before any of its data exists):**
  - **Data:** the monthly shadow exports, event dates from 5.12.2026.
  - **Rule:** the Real track's gates from 08:00 local, rounded confidence 95 or
    96, one buy per bucket at its first qualifying hour, scored at the NO cost
    (`1 − YES bid`).
  - **Bar:** ≥ +2¢/share and t ≥ 2 (clustered by city-day).
  - **When:** judged once, at the first export that brings it to ≥ 500 buys.
    No earlier stop on a good month.
  - **Context:** 91–94% and 97–99% reported beside it.
  - **Without a code change:** the setting *Real track min confidence*
    (`realtrack_min_confidence`) is on the Settings tab. It is a floor, so 0.95
    also takes 97–99%.
- **Status:** open (forward check registered; nothing changed in the bot).

### R-2026-12-04a · Real track, 270 settled buys — cities, confidence, hours, price: what is real?
- **Question (owner, 4.12):** "some cities are very good and some are not" — all
  insights by city, percentages, alert hours.
- **Data:** the owner's Real track CSV of 4.12 (270 settled, event dates
  22.11–4.12, 222 city-days, 42 cities); for an out-of-period check, the shadow
  study 1–21.11 under the same gates (442 buys, dates the live file does not
  cover). Script `47_` (P&L per share, t clustered by city-day).
- **Overall:** the bot said 94%, it won **64%**, the price said 68% (paid 67.9¢):
  **−3.4¢/share (t −1.33), −$46.20 at 5 shares.** In 20,000 simulated worlds
  where every price is exactly right, 90% of totals fall between −$56 and +$54:
  the result is what a fair price gives, nothing more. Shadow 1–21.11: +0.2¢.
- **Cities — the spread is the spread luck makes:**
  - best Lucknow +$9.95 (9 buys), Wuhan +$9.92, Helsinki +$7.40 (5 of 5);
  - worst Busan −$13.80 (9 buys, won 33%), Singapore −$13.75, Manila −$12.25;
  - most cities have 1–15 buys;
  - with the market right, a city as good as Lucknow shows up 1.2 times per
    world, and one as bad as Busan 0.39 times;
  - the spread of city results (sd $5.38) is as wide or wider in 26% of the
    simulated worlds.
  - **No persistence:**
    - correlation of city P&L between the two halves of the live file **+0.07**
      (the first half's best third made −273¢ in the second half, its worst
      third −280¢);
    - correlation between shadow 1–21.11 and live 22.11+ is **+0.11**; 24 of 42
      cities have the same sign (50% by chance);
    - flips: Warsaw −221¢ → +105¢, Wuhan −142¢ → +198¢, Mexico City −128¢ →
      +122¢, Singapore +84¢ → −275¢, Manila +72¢ → −245¢.
  - Negative in both periods (to watch, not to act on): Munich (39 buys,
    −250¢), Busan, Qingdao, Chengdu, Wellington, Taipei, Milan, São Paulo.
  - §1 item 8 again: city results do not carry over from one period to the next.
- **Confidence (the owner's frame):**

  | bot said | live won | live paid | shadow won | shadow paid |
  |---|---|---|---|---|
  | 91–92% | 57% | 64.6¢ | 66% | 65.1¢ |
  | 93–94% | 64% | 67.8¢ | 64% | 67.2¢ |
  | 95–96% | 72% | 70.4¢ | 75% | 69.9¢ |
  | 97–99% | 70% | 72.0¢ | 71% | 70.9¢ |

  The bot's percentage is about 25–35 points too high at every level; the price
  is within a few points of the outcome. 95–96% is positive in both (+1.9¢ /
  +5.1¢, neither significant).
- **Hours (live, local):**
  - 00:00–00:59: −6.1¢ (n 118);
  - 01–05: −1.6¢ (n 59);
  - 06–07: +22.5¢ (n 9, too few to read);
  - 08:00 and later: **−3.7¢ (n 84, t −0.77)**. The 08:00 start (R-2026-12-01c)
    is a convenience; it does not make the track profitable.
- **Slices that looked strong live and vanished on other dates:**
  - **paid 60–70¢:** live won 46%, −18.7¢ (t −3.23); shadow 1–21.11 won 67%,
    +2.2¢. Bands either side are positive live (0–60¢ +5.8¢, 80¢+ +19.3¢), so
    it does not even rise steadily with price. **Noise.**
  - Edge 25–30 points: −20.2¢ (t −3.04), the same buys seen another way.
- **"Regular bot already held":** held −6.8¢ (t −2.05, n 193) vs not held
  +4.9¢ (n 77). The gap is at 00:00 (−9.4¢ vs +14.8¢, n 16) and 01–07; **from
  08:00 it is gone** (−3.9¢ vs −3.3¢). One of ~30 cuts, no shadow check possible
  (the column is live-only). Not acted on.
- **Hong Kong:** the track bought it twice (both won), although HKO settles it
  and the bot reads the airport (§1 item 9, not fixed).
- **Decision:** nothing to change on this evidence. A city filter would need either reasons written
  down before looking (Adama / the Forecaster, as R-2026-12-01b) or months not yet seen. The
  monthly shadow exports give ~10 buys per city per month under these gates.
- **Status:** open (city question needs more months); 60–70¢ band rejected as noise.

### R-2026-12-02b · Several Real track buys on one city-day — "surely one of them loses"?
- **Question (owner, 2.12, Mexico City as the example):** the Real track often
  sends 2–3 NOs on the same city-day (Mexico City 27.11: NO 13/14/15 °C; 28.11:
  NO 11/12/13; 2.12: NO 23/24). Isn't that excessive, since one of them is bound
  to lose? What do we learn?
- **Data:** the owner's Real track CSV of 1.12 (210 settled, event dates
  22–30.11, 172 city-days); the shadow study replayed under the Real track's
  gates from 08:00 local (as `44_`; 372 buys, 332 city-days, 1–27.11). Script `46_`.
- **Arithmetic first:** exactly one bucket resolves YES, so of k NOs on one
  city-day **at most one can lose** — 0 of 504 city-days had two losing NOs. The
  k NOs are one bet that the max is *not* in that set. Two NOs at 59¢ + 67¢
  (Mexico City 2.12) pay +74¢ if the max misses both and −26¢ if it hits either.
  The break-even is 26% for a miss, which is exactly what the prices say.
- **What the data says about those days:**

  | | city-days with 2+ buys | bot said "max lands in one of them" | the price said | happened |
  |---|---|---|---|---|
  | live | 34 | 13% | ≥ 70% | **74%** |
  | replay from 08:00 | 39 of 332 (12%) | 12% | ≥ 71% | **82%** |

  The owner's instinct is right in practice: on a 2-buy day a NO lost on 70%
  (live) / 82% (replay) of days. The market was right and the bot was not. Buying NO on
  two adjacent buckets means betting against the market's two favourites, and
  they were the favourites for a reason. This is §1 items 3–4 (the bot's
  confidence is inflated; the price is calibrated) seen one day at a time, not
  a new effect: on 1-buy days the same holds bucket by bucket (paid ~68¢, won ~67%).
- **Money — does "one buy per city-day" help? Not shown:**
  - 2nd buy of a day: live **+9.4¢** (n 34, t +1.27), replay **−8.8¢** (n 39, t −1.09). Opposite signs, neither real.
  - "first buy only" vs "every buy": live −3.5¢ vs −2.2¢; replay −0.2¢ vs −1.0¢.
  - Per buy on 2-buy days vs 1-buy days: live −1.4¢ vs −2.4¢; replay −5.7¢ (t −1.70) vs +0.2¢.
  - Nothing to adopt on money grounds. What changes is the experience: a 2-buy day
    usually ends red (median −25 to −28¢ for the day) while a 1-buy day usually
    ends green (median +22 to +25¢). The expectation per share is about the same.
- **Already smaller since 08:00:** live buys from 08:00 local had only 1 multi-buy
  day in 48; the replay of the 08:00 rule has 12% of city-days with 2+ buys.
- **Mexico City in the owner's file:** 13 settled buys, 7 days, +11.4¢/share; the
  two losses fell on the two 3-buy days (27.11 −35¢, 28.11 −22¢ for the day).
  That is 7 days, far too few to say anything about the city.
- **Decision (owner, 2.12):** wait for now, and keep it in mind in later
  research. Not built. The option on the table: a convenience setting "at most N
  Real track buys per city-day", like the start hour, with the money question open.
- **Carry forward into every later study:**
  - score and count by **city-day**, not by buy;
  - a city-day with 2+ NOs is a bet against the market's favourites — check how
    any new rule behaves on those days separately;
  - the paired shadow replays (R-2026-12-01c) can also report "first buy per
    city-day" vs "every buy", at no extra cost.
- **Status:** parked (owner, 2.12 — wait, keep in mind).

### R-2026-12-02a · Per-city morning-model test, June–November — RESULT: fails both pre-registered bars
- **Question:** the test fixed in R-2026-12-01b before any June–October number
  was seen. Rule, cells, split and bars unchanged.
- **Data:** 8,058 city-days at 12:00 local with the method (6.6–27.11.2026, 47
  cities); 13,212 picks (|P3 − YES mid at 12:01| ≥ 10 points). Script `43_ analyse`.
- **All cities pooled:** discovery +0.1¢ (t +0.22, n 6,665), confirmation −0.2¢
  (t −0.38, n 6,547). In the owner's frame (YES picks): **the method said 32%,
  they won 14%, the market's mid was 13–14%** — the price was the accurate one,
  again (as R-2026-12-01a on November alone).
- **Bar 1 — group A pooled per season (≥ +2¢ and t ≥ 2 in both halves): fails.**
  Summer A −1.3¢ (t −0.79) / −1.5¢ (t −0.92); autumn A −0.3¢ (t −0.22) / −2.6¢
  (t −2.26). The cities the Forecaster and Adama expected to carry the morning
  error did *worse* than the rest.
- **Bar 2 — single city × season cells: fails.** 3 of 96 cells passed discovery
  (~2.2 expected by chance): Amsterdam autumn +12.7¢ → confirmation −7.7¢;
  Jeddah summer +20.4¢ → +0.3¢; Toronto summer +17.5¢ → −4.0¢. **0 confirmed.**
- **Unplanned observation (not a pass; recorded so nobody rediscovers it as new):**
  the cities *outside* summer group A — 36 cities, the complement nobody named —
  made +2.7¢ (t +2.68) / +2.1¢ (t +2.19) at the mid in summer, both halves.
  Checked with script `45_`: t clustered by date +2.28 / +2.30; YES and NO alike
  (+2.4 / +2.3¢); not one city (25 of 37 positive; leaving out any one city keeps
  t ≥ 2.79); all three months positive (+2.1 / +2.2 / +2.7¢). But:
  - at **mid + 2¢ it is +0.7¢ / +0.1¢** — nothing after the cost of taking;
  - the **same cities in autumn lost** (−1.8¢, t −2.19 by date / −0.9¢);
  - it runs **against** the physical pre-registration (group A, the cities with
    a reason, lost), so it is a summer-wide drift of the market against the
    models, not a per-city weather mechanism;
  - in the owner's frame the method is still far off: e.g. mid 10–20¢ YES picks,
    method said 34%, won 16%, mid 14%. The method is not right — the market is
    off by ~2 points in the direction of the disagreement.
  Selected after seeing the data, among 4 groups. Not taken to Mr. Mispar or the
  Challenger: nothing passed and nothing is proposed. If anyone wants it, the
  only honest test is summer 2027, written down before June, scored after the
  cost of the fill (a maker fill at the mid is adverse news, R-2026-11-29e).
- **Decision:** the morning-model idea is closed for trading — pooled
  (R-2026-11-30a, c), in November per city (R-2026-12-01a) and now per city ×
  season over six months. The forecast-correction lesson in §1 item 3 stands.
- **Status:** closed (null result).

### R-2026-12-01c · Real track: start the alerts at 06:00 local instead of midnight?
- **Question (owner, 1.12):** stop the Real track's alerts right after local
  midnight — start at 06:00 or later?
- **Data:** the owner's Real track CSV (232 buys, 210 settled, events 22–30 Nov,
  all NO, all but one α); the shadow study 1–27 Nov for the replay.
- **Method:** `44_realtrack_start_hour.py`. Live: P&L per share by the local hour
  of the buy, clustered by event. Replay: the Real track's gates on the hourly
  shadow snapshots (event day, NO, α ≥ 91%, spread ≤ 10¢, edge 15–45¢), one buy
  per bucket at the first qualifying hour at or after the start hour — starting
  later is not deleting the early rows, since a bucket skipped at night can
  qualify later at a later price.
- **Live:** before 06:00 154 buys, won 64.3% at 67.6¢, **−3.3¢/share** (t −0.89);
  06:00 and after 56, won 69.6% at 69.0¢, **+0.7¢** (t +0.11). The difference is
  noise (t ≈ 0.5). 06–09 +8.3¢ (n 20) but 09–12 −5.5¢ (n 31): no pattern.
- **Replay (Nov 1–27):** start 00:00 542 buys, −0.8¢/share (t −0.43); start 06:00
  430, **−0.8¢** (t −0.40); start 09:00 330, −2.2¢. Of the 394 buckets that first
  qualify before 06:00, 282 (72%) qualify again from 06:00 — same win rate
  (65.2%), paid 0.7¢ more. So a 06:00 start cuts the alerts by ~20%, not ~73%.
- **In the owner's frame:** at every hour the alerts say 91–97% and win ~65%, at a
  price of ~67¢ — the price is right and the stated confidence is not (§1 item 4).
  The hour changes neither.
- **Replay at 08:00 (the owner's choice; run after the Challenger asked):** 372
  buys, won 66.7% at 67.7¢, **−1.0¢/share** (t −0.46) vs −0.8¢ from midnight. Of
  the 425 buckets that first qualify before 08:00, 255 (60%) qualify again from
  08:00 — paid 1.3¢ more, same win rate; 170 are never bought (−2.3¢ at night).
  So 08:00 cuts the buys by ~31%, with no measurable change in money.
- **Decision (owner, 1.12):** start at **08:00 local**, as a Settings-tab parameter
  (`realtrack_start_local_hour`, 0–23, 0 = midnight), to collect data and see who
  is right. A signal before the hour is not noted at all — not recorded, not
  sent — so the bucket is still bought and announced if it qualifies again from
  the hour (the table holds one buy per bucket and side; recording it silently
  at night would block the morning alert). The research track is untouched. The
  alert's rule line and the tab's Rule card show the hour. 9 tests, all failing
  on the old code.
- **Challenger (C-2026-12-01a):** the design holds (city clock via ZoneInfo: DST
  and +5:30/+13 offsets are right; days-ahead signals simply wait for the hour).
  Three conditions, all taken: (1) measure 08:00 itself (above); (2) "who is
  right" will not be settled by live rows — live 08:00+ buys vs replayed night
  buys mixes two clocks and is unpaired. The answer is the **paired replay**
  (start 00 vs 08 on the same buckets, `44_ replay`). The two differ only on the
  buckets that never come back (~6 a day) and ~1.3¢ on the rest; showing a 5¢
  difference needs ~700 such buckets, **about 4 months**; (3) the shadow study
  keeps 45 days, so its CSV must be **downloaded monthly** (free; nothing new in
  the database). The live record mixes rows from before and after the change:
  judge from the deploy date (the tab's from-date filter).
- **Status:** adopted when merged (convenience; the money question stays open,
  judged by the paired replay).

### R-2026-12-01b · Per-city test of the morning-model idea — PRE-REGISTRATION (written before any June–October result)
- **Owner's go:** 1.12. Data: June–November 2026, 47 cities (not Hong Kong).
  Models: `38_` (runs available at 10:00/11:00 local). Reports: IEM's archive for
  June–October (`42_ metar`: the station's regular report minutes, receipt =
  observation + the station's 90th-percentile November delay); aviationweather
  for November. Prices: `42_ market` (minute mids 09:00–14:00 local), November
  from `04_`. Outcome: the bucket that resolved YES.
- **Rule under test (fixed):** at **12:00 local**, method **P3** (each model's max
  + its rolling bias + k·its anomaly over the last 3 h, k fitted on previous
  days; `39_`), N(μ, σ) truncated at the running max; a bucket is a pick when
  |P3 probability − YES mid at 12:01| ≥ 10 points (YES if above, NO if below);
  scored at the **mid** (the owner's frame; execution is a separate question),
  and also at mid + 2¢ for reference.
- **Cells:** city × season — summer = Jun–Aug, autumn = Sep–Nov (by month).
- **Split (changed from "Jun–Sep vs Oct–Nov" so both halves hold both seasons):**
  discovery = days 1–15 of every month, confirmation = days 16–end.
- **Pre-registered expectations** (the Forecaster on the weather regime, Adama on
  the site; neither saw any data). Group A = Forecaster "likely" for that season
  and Adama not "decouples":
  - **Summer A (11):** Ankara, Austin, Chongqing, Dallas, Helsinki, London,
    Madrid, Moscow, Paris, Seattle, Warsaw.
  - **Autumn A (20):** Amsterdam, Ankara, Atlanta, Beijing, Chengdu, Chicago,
    Guangzhou, Helsinki, London, Lucknow, Madrid, Mexico City, Moscow, Paris,
    Qingdao, Seattle, Taipei, Toronto, Warsaw, Wuhan.
  - Adama "decouples" (site): Busan, Cape Town, Denver, Houston, Istanbul,
    Jeddah, Karachi, Los Angeles, Manila, Miami, New York, Panama, San Francisco,
    São Paulo, Seoul, Shanghai, Shenzhen, Tel Aviv, Tokyo, Wellington. Full tables:
    `team/forecaster/2026-12-01-preregistration.md`,
    `team/adama/2026-12-01-preregistration.md`.
- **Pass bars (fixed now):**
  1. **Group A, pooled per season:** mean (won − mid) ≥ +2¢ with clustered t ≥ 2
     (by city-day) **in both halves**.
  2. **Any single city-season cell:** discovery mean ≥ +3¢ and t ≥ 2, then
     confirmation mean ≥ +3¢ and t ≥ 2 — only cells that pass discovery are
     looked at in confirmation; ~94 cells, so ~2 pass discovery by chance alone.
  3. Every passing cell is reported in the owner's frame (method says X% → won
     Y%, market Z%), with the result at mid + 2¢, and goes to Mr. Mispar and the
     Challenger before anything is built.
- **Known contamination:** November was looked at pooled (R-2026-11-30a, c) and
  per city by error size only (`39_` C4); no per-city trading result was seen.
- **Status:** run 2.12 — **fails both bars**; results in R-2026-12-02a.

### R-2026-12-01a · The morning-model idea in the owner's frame: success rate vs price, no spread; six months exist
- **Owner (1.12):** test per city, and judge success rates before execution — a
  bid below the ask may fill (now standing rules, §2).
- **Success rate vs price, at the mid (script `39_`, no spread cost):** buckets
  where the method's probability was ≥ 10 points above the YES mid —

  | hour | method said (P0 / P3) | market mid | actually won |
  |---|---|---|---|
  | 10:00 | 29% / 30% | 11% / 12% | 11% / 12% |
  | 11:00 | 29% / 30% | 11% | 10% / 11% |
  | 12:00 | 31% / 33% | 10% / 12% | 10% / 12% |
  | 13:00 | 33% / 36% | 11% / 13% | 10% / 12% |

  (426–736 buckets per cell.) The method's success rate is overstated and the
  market's price was the accurate one — before any spread. A bid below the ask
  does not rescue a forecast that is less accurate than the price (and fills far
  below the ask are news: R-2026-11-29e, D).
- **Data for the per-city test exists:** Open-Meteo's single-runs archive serves
  all 7 models from **June 2026** (not May); Polymarket had daily markets in
  Panama, Chicago, London, Seoul, Istanbul and Tokyo on 15 June, 15 Aug and 15 Oct
  (checked). About 180 days per city, summer and autumn.
- **Proposed (needs the owner's go):** per city, discovery June–September,
  confirmation October–November; the Forecaster and Adama write down, before
  any result, which cities should carry the morning error to the max and why;
  the pass bar fixed in advance (calibrated success rate above the price in the
  confirmation months). Free APIs, ~1–2 days of downloading.
- **Status:** open (per-city test proposed).

### R-2026-11-30c · "Models that are right are right all day" — hour by hour, and the money test at 12:00–13:00
- **Question (owner, on R-2026-11-30a):** "every day X models are right and Y
  wrong — it makes sense that they are right or wrong through most of the day."
  Is that so, from which hour, and does it beat the market later in the day?
- **Data:** as R-2026-11-30a — the run each model had at 10:00 (`38_`), routine
  METARs, minute mids; 960 city-days with a market (6–26 Nov).
- **1. Hour by hour (script `41_`):** a model is RIGHT when its max + its usual
  bias falls in the winning bucket (1 °C; 2 °F in the US). On average **2.3 of 7
  models are right**; on 17% of days none is; the 7-model mean is right on 44%.
  At each hour, the model whose error at that hour (vs its usual error then) was
  smallest / largest, and the market's favourite at that hour:

  | hour | rank corr (t) | closest right | furthest right | random model | market favourite wins |
  |---|---|---|---|---|---|
  | 07 | +0.04 (3.1) | 35% | 32% | 33% | 54% |
  | 09 | +0.10 (6.3) | 34% | 28% | 33% | 55% |
  | 10 | +0.18 (9.4) | 36% | 24% | 33% | 56% |
  | 11 | +0.30 (15.5) | 40% | 18% | 33% | 58% |
  | 12 | +0.43 (28.8) | 45% | 14% | 33% | 63% |
  | 13 | +0.49 (28.6) | 47% | 13% | 33% | 71% |
  | 14 | +0.54 (35.3) | 52% | 12% | 33% | 81% |
  | 16 | +0.35 (24.6) | 44% | 18% | 33% | 97% |

  **The owner is right that it persists — but it builds up only towards the
  peak:** in the early morning the closest model is as good as a random one;
  from ~11:00 the error at that hour separates right from wrong models; by then
  the market's favourite is right far more often, at every hour.
- **2. The money test at 12:00 and 13:00 (script `39_ … 12,13`, the 11:00 runs —
  older than necessary, no look-ahead):** the shrunk correction now clearly
  helps — P3 − P0 = −0.09 / −0.16 °C (t −5.9 / −9.1); the owner's literal version
  is still worse at 12:00 (+0.18 °C) and about even at 13:00 (+0.05). Against the
  market: Brier 0.141 (market) vs 0.181 (P3) at 12:00; the favourite wins 64% /
  70% vs P3's top bucket 50% / 56%; every trade rule loses 1.9–4.3¢/share (t −1.9
  to −3.4); when the correction moves a bucket, the price already has it (C2
  −0.3¢ / +0.1¢, t < 1). Pre-registered stable group: P3 −0.13 / −0.22 °C, trades
  −1.7 / −3.6¢.
- **Decision:** the idea is right about the weather and wrong about the money: the
  information becomes strong only when the day's max is largely observed, and
  the market prices it before and better. **Rejected as a trading rule at every
  hour tested (10–13).**
- **Status:** rejected.

### R-2026-11-30b · Nearby paper test: the +30 min column flatters wide books; Istanbul is not evidence yet
- **Question (owner, 30.11, screenshot of Istanbul's rows: 5 settled, all won, two
  buyable at 88–89¢ → +11 / +12¢):** is there already something, and how do we
  learn from it?
- **Data:** the Nearby tab's CSV of 29.11 (53 live signals, 17–29 Nov, 51
  settled); script `28_`'s November replay (68 signals). Script `40_`.
- **Numbers:**
  - At the mid everything looks strong: won − mid **+16.7¢ (t 3.4)**, +30 min move
    of the mid **+14.6¢ (t 6.2)**. That is the wide books: with spread > 15¢ (37
    signals, mean ask 88¢) won − mid +25.0¢ but **won − ask +3.6¢ (t 0.6)** — the
    "+30 min" there is mostly the bid catching up to the ask (Istanbul 25.11: ask
    99¢, bid 53.6¢, "+23¢"). Spread ≤ 15¢ (14): won − ask −9.5¢ (t −1.0).
  - At the price one could pay: buyable +2.3¢ (n 18, t 0.3); any ask ≤ 92¢ +2.2¢
    (n 27, t 0.3).
  - Pre-registered split (R-2026-11-29i: does the price wait for the report?):
    live, ask ≤ 92¢ — "waits" +12.4¢ (n 9, t 0.9), "falls" −7.1¢ (n 6), others
    −0.9¢ (n 12) — the expected direction; but the November replay says the
    opposite — "waits" +6.9¢ (n 26), "falls" +13.7¢ (n 11). **The split does not
    hold.** Istanbul's 5/5 is the same story as R-2026-11-29f's (overlapping days).
- **Decision:** nothing changes; judge the nearby test pooled and **at the ask,
  never by the mid or the +10m / +30m columns** on a book wider than ~15¢. The
  owner: "only the ask matters — we hold to the end". **Built (30.11, approved,
  C-2026-11-30b):** the tab's columns and card now show the ask's move 10 / 30
  min after the signal (what buying later would have cost; migration 037,
  `ask_10` / `ask_30`); rows before 30.11 show "—"; the mid's move stays in the
  JSON for research only.
- **Status:** open (nearby test running; ~230 signals needed to show +7¢).

### R-2026-11-30a · The owner's intraday idea: the model that tracks this morning best → today's max
- **Question (owner):** on the event day, compare each model's hourly forecast
  with the METARs observed so far; does the model that tracks the morning best —
  or every model corrected by its morning error — tell which bucket wins (e.g.
  Panama 33 vs 34 °C) before ~11:00 local, earlier than the market?
- **Data:** 47 cities (not Hong Kong), 1–27 Nov. Forecasts: the freshest run
  with init ≤ T − 8 h of 7 global models (ECMWF IFS, GFS, ICON, JMA, GEM, ARPEGE,
  UKMO), exactly as issued (Open-Meteo single-runs API, script `38_` — no
  look-ahead). Routine METARs received by T; minute YES mids 2–26 Nov. With ≥ 5
  previous days per model: 686 city-days at 10:00, 1,053 at 11:00 (in late
  November the 10:00 window is empty in Helsinki and Moscow).
- **Method (script `39_`, design fixed beforehand with the Forecaster):** morning
  error per model = mean(observed − forecast) over reports in
  [max(sunrise + 1.5 h, T − 3 h), T); its anomaly = minus the same model's usual
  morning error on the previous ≤ 14 days. Predictors of the max: **P0** the
  bias-corrected mean of the 7 models (no morning information); **P1raw** the
  owner's version literally (the model with the smallest raw morning error);
  **P1** the same on the anomaly, bias-corrected; **P2** every model shifted by its
  full anomaly; **P3** shifted by k·anomaly, k fitted on previous days. Scored by
  error vs the settled max, then against the mid at T + 1 min (pay mid + 2¢).
- **Numbers (10:00 / 11:00):**
  - **The morning does point to the closer model:** across models, rank
    correlation of |morning anomaly| with |max error| +0.07 (t 4.4 by date) /
    +0.135 (t 10.4). The morning-best model beats a randomly chosen single model
    by 0.09 °C (t −4.0) / 0.12 °C (t −6.9).
  - **But one model, even the right-looking one, is worse than the mean of 7:**
    P1 − P0 = +0.14 / +0.10 °C (t +5.4 / +4.8). The literal version, which keeps
    each grid point's fixed bias, +0.39 / +0.26 °C (t +9.6 / +9.3); Panama +0.38 at
    11:00 (t 3.4) — its top bucket won 12–18% vs ~50% for P0 and the market (n 16–17).
  - **A model's morning miss carries into its max:** k = 0.34 / 0.43. Shifting all
    models by that (P3) beats P0 by 0.03 / 0.05 °C (t −2.2 / −3.9) — 0.06 / 0.08 °C
    on the third of days with the largest model spread. The full shift (P2) is
    worse (+0.16 / +0.08).
  - **The market is far ahead:** Brier at 10:00 0.138 (market) vs 0.166 (P3), 0.168 (P0);
    the market's favourite bucket wins 57% / 59%, P3's 44% / 47%. Every trade rule
    (edge ≥ 5 / 10 / 15¢) loses 1.6–3.9¢/share (t −1.4 to −3.6). When the morning
    correction moves a bucket's probability by ≥ 3 points, the outcome does not
    beat the price in that direction: −1.6¢ (t −1.3) / −1.1¢ (t −1.2) — the price
    already has it.
  - **Subgroups:** the Forecaster's pre-registered stable inland group (Atlanta,
    Chicago, Toronto, Moscow, Munich, Milan, Mexico City) — P3 −0.07 to −0.10 °C,
    trades −3.7 / −2.7¢ (t −1.0). High-spread days (cut chosen on this data): C2
    −1.6¢ / −1.3¢ (upper 95% bound at 11:00 ≈ +1.9¢, below the half-spread);
    trades +0.4 to +1.2¢ with a standard error of ~2¢ — noise.
- **Team:** the Challenger (C-2026-11-30a) re-ran the rows (script
  `39_review/challenger_c39.py`) and corrected the first write-up — the pre-check
  is not a coin flip, and "pick one model" must be compared with a single model,
  not the 7-model mean. It found nothing that turns this into money.
- **Decision:** no trading rule, nothing built. The owner's intuition is right in
  direction — the morning does say which model is closer, and about a third to
  a half of a model's morning miss carries into its max — but the gain is ~0.05 °C,
  and by 10:00 the market already prices it. **Next (not recommended):** only a
  forward month with fresher runs (12Z, HRRR) plus AIFS on high-spread days,
  passing at C2 > +2¢.
- **Status:** rejected as a trading rule.

### R-2026-11-29k · Live check: nearby paper test and the Real track (owner's CSVs, 29.11)
- **Nearby paper test** (17–29 Nov, 53 signals): 19 buyable, 18 settled, **won 13
  (72%) at a mean ask of 69.9¢ → +2.3¢/share (t 0.34 by date)**. Not buyable: 33
  settled, 91% won at 92.2¢ → −1.3¢ (the market already had them). Consistent in
  sign with November's replay (+6.7¢, R-2026-11-29f) but noise at this size; per
  city 1–2 buyable signals (Tokyo 0/2, Seoul 1/2, Istanbul, São Paulo, Miami 2/2) —
  nothing can be read per city. ~230 signals are needed to show +7¢.
- **Real track** (22–29 Nov, 184 buys, 173 settled; overlaps R-2026-11-27a's
  21–27.11): won **66.5% at 68.4¢ → −1.9¢/share** (t −0.58), −$16.23 at 5 shares.
  The stated confidence is inflated as before: "91–93%" won 59.6%, "94–95%" 72.3%,
  "96–97%" 78.1% — the price was the better estimate. Below 70¢: 78 buys, 52.6% won,
  −6.8¢ (−$26.65); 70¢ and up: 95 buys, 77.9%, +2.2¢ (+$10.42); same sign in both
  halves, not significant — the ≥70¢ question stays as R-2026-11-27b left it.
- **Decision:** no change. The nearby paper test keeps running; judge it pooled.
- **Status:** open (nearby, live); Real track — no edge, as before.

### R-2026-11-29j · Live sensor feeds abroad: Munich, Singapore and Tel Aviv fail
- **Question:** R-2026-11-29i's two keyless candidates for a free live feed of the
  settlement airport's sensor, in cities where the price waits for the report.
  The owner approved three hosts for the cloud sessions (opendata.dwd.de,
  api.data.gov.sg, api-open.data.gov.sg); nothing in the bot changed.
- **Munich (DWD 10-minute data, station 01262 München-Flughafen; history since May
  2025, 0.1 °C):** the reading at each routine METAR's minute rounds to the METAR's
  whole °C on **89.6%** of 1,341 reports (below the 95% bar; 79% at ±10 min). The
  "now" file is rewritten about every 30 min: at 20:16 UTC the newest reading was
  19:20 — a 30–55 min delay, against reports every 30 min. **Fails** on both.
- **Singapore (NEA one-minute air temperature, station S24 "Changi Meteorological
  Station", ~1 km from WSSS; script `36_`):** live and fast — readings appear
  ~3.5 min after their time (script `37_`, 29.11) — but not the METAR's
  instrument: the reading rounds to the METAR's whole °C on only **63–65%** of
  1,278 reports (mean +0.12 °C). The script-34 test on 2–26 Nov: margin 0 °C 52
  crossings, 61.5% died, **−4.1¢**/share at the +1 min mid (t −1.08); margin
  0.5 °C 28 crossings, 82.1% died, **+3.7¢** (t 0.58), −0.1¢ at +5 min. **No edge.**
- **Also measured:** IEM's US one-minute archive runs ~28 h behind (21:05 UTC 29.11 →
  last reading 17:23 UTC 28.11) — not live, but enough for an out-of-sample re-run
  of `34_` on 27 Nov onward within days.
- **Tel Aviv (IMS; owner approved ims.gov.il and api.ims.gov.il):** the API needs a
  token by e-mail (`Authorization: ApiToken …`), but IMS's public
  `imslasthour.xml` (no key, 10-minute values for ~85 stations) already shows the
  answer: **no IMS station at Ben Gurion airport**. The nearest, Bet Dagan (~6 km),
  read 15.8 °C at 21:20 UTC when the LLBG METAR said 17 °C, and the file was ~35 min
  behind (21:55 UTC → newest 21:20). **Rejected without requesting a token.**
- **Decision:** all three rejected. Madrid (AEMET) needs a key and its open data is
  hourly; no other city in the "price waits" list has a known free sub-hourly
  feed from the airport's own sensor. The US gap stays open with no live source.
  **Next:** the out-of-sample re-run of `34_` on 27 Nov onward, scheduled for
  10.12 with the pass rule fixed now: margin 1 °F positive at the +5 min mid with
  clustered t > 2.
- **Status:** rejected (Munich, Singapore, Tel Aviv); sensor gap open.

### R-2026-11-29i · Faster free feeds: none for the report; the airport sensor leads the market by ~40 min
- **Question (owner: "keep looking for free faster sources — I believe there are"):**
  is any free feed faster than aviationweather, and is there a gap between what
  the station measures and what the market prices?
- **1. IEM vs aviationweather, live (script `33_`, 29.11 13:06–15:06 UTC, 12
  stations):** IEM was never ahead (0–3 min behind); aviationweather shows a report
  within ~30 s of its `receiptTime`. The delay is upstream: receipt 2.5–3.8 min
  after the observation in the US, ~5 London/Ankara, 5–9 Tokyo, ~7 Toronto, ~8
  Kuala Lumpur, 13–15 Mexico City. IEM's MADIS 5-minute readings (`asos.py`
  `report_type=1`) were ~40 min late and whole °C. Everything else tried (national
  services, D-ATIS, VATSIM, Synoptic, CWA, JMA, Environment Canada, MGM, SMN,
  MetMalaysia, data.gov.sg) is refused by these sessions' proxy.
- **2. Idea E in all 48 cities (script `32_`, 2–26 Nov):** 6,820 buckets killed by
  a routine report (0 won). Trades at an implied YES ≥ 5¢ in the 15 min before the
  observation 12,526 ($64.6k), between observation and receipt 1,775 ($17.8k),
  **after receipt: one trade of $0.12 in 0–15 min, in every city** — Mexico City
  included, where receipt takes 16 min. No market hit the 5,000-trade cap. Idea E
  is dead everywhere, not only in the US.
- **3. The airport sensor vs the market (script `34_`, 11 US cities, 2–26 Nov):**
  IEM's archived one-minute ASOS readings (whole °F; the reading 2 min before each
  METAR matches it to 0.1–0.2°F, so the clock is right). On buckets that died, the
  sensor crossed the top a median **41 min before the killing report**; the price
  fell a median 2.2 min after the observation. Unconditional rule (pre-stated
  margins 0 and 1°F): the first minute the reading exceeds a bucket's top by more
  than the margin while the reports still allow it and YES ≥ 2¢ → buy NO at the
  mid 1 min later.
  - **Margin 1°F:** 291 crossings, 166 city-days, 89.3% died, NO priced 0.764 →
    **+13.0¢/share** (t 7.9 by city-day; 8.5 / 10.0 / 9.1 clustered by city-day /
    date / city); scored on settlement +13.7¢ [+10.5, +16.7]. Halves +13.0 / +13.0;
    four ~6-day blocks 11.7 / 15.8 / 11.7 / 16.2; all 11 cities positive. By entry
    delay: +5 min +11.4¢, +10 min +7.4, +15 min +5.3, +20 min +4.1, +30 min +2.0 (t 1.5).
    Crossings ≥ 10 min before the next report +11.4¢ (t 6.4) — not the report race.
  - **Margin 0°F:** 473 crossings, 75.9% died, +7.9¢ (t 5.2); halves +8.2 / +7.6.
  - The YES mid does not move across the crossing (−0.5¢ from t−1 to t+1): nobody
    trades on the sensor. Losing cases: 31 of 299 not killed, 29 of those won.
  - **Execution:** NO buyers in the first 2 min paid a median +3.0¢ over the NO
    mid (n 68); with 5 min latency and 3¢ cost **+8.8¢/share (t 5.7)**, about +20%
    per $ staked [+10%, +32%]. Thin: a median $27 of NO taken in those 2 min
    (quartiles $10–64). ~349 crossings a month in the 11 cities.
  - **Consistent with idea C (`25_`):** the whole-°C 5-minute readings only show a
    crossing when it is 2–3°F past the top, by when the market knows; of the 36
    crossings only this rule caught on 22–26 Nov, the 5-min feed never showed 33.
    The edge depends on the feed's resolution.
  - Mr. Mispar and the Challenger both tried to break it and could not (artefacts,
    look-ahead, clustering, stale mids, fat tails, multiple testing). Mid-price,
    archive-only, one month and one season; the archive may be cleaner than a live
    feed. **There is no known free live source of these readings in the US.**
- **4. Where does the price wait for the report? (script `35_`)** Buckets killed by a
  report, YES ≥ 5¢ 15 min before: share of that price left 1 min before the
  observation. Waits (≥ 85%): Munich 91%, London 85%, Milan 88%, Madrid 97%,
  Tel Aviv 97%, Istanbul 97%, Ankara 95%, Moscow 94%, Singapore 86%, Kuala Lumpur
  92%, Mexico City 90%, Manila, Karachi, Lucknow; US pooled 78%. Falls before the
  report: Panama 17%, São Paulo 26%, Amsterdam 29%, Taipei 33%, Jeddah 33%, Tokyo
  40% — someone there trades on something faster than the report. Conditioned on
  the bucket dying (read across cities); n 11–40 per city.
- **Decision:** nothing built. Open: a free live feed of the settlement airport's
  own sensor in a city where the price waits. Candidates, keyless: Munich (DWD
  10-minute data, airport station), Singapore (NEA one-minute readings — not the
  airport sensor); with a free key: Tel Aviv (IMS), Madrid (AEMET). Reports there
  come every 30 min, so the window is at most ~25 min minus the feed's delay.
  Conditions (Challenger, C-2026-11-29d): the feed's value at the METAR minutes
  must match the METAR's whole °C ≥ 95% of the time; the script-34 test on its
  archive (~100–150 crossings); a live log with a median lead ≥ 10 min; then a
  paper alert. Free out-of-sample check with no feed: re-run `34_` unchanged on
  27 Nov–31 Dec when the archive is out. Hong Kong (HKO publishes its own max
  live) and the "falls before" cities are out.
- **Status:** E rejected in all cities; faster METAR feed — none found; sensor gap
  **open** (real on the archive, no live feed yet).

### R-2026-11-29h · Filtering the nearby neighbours by physics (peak timing) — no improvement
- **Question (owner: "not everything fits every city"):** do neighbours that peak at
  a different time from the settlement station (sea vs land, valley, offshore) spoil
  the nearby signal, and does dropping them help?
- **Method (Adama, outcome-free, pre-registered):** from November METARs, each
  neighbour's daily peak hour vs the settlement station's; keep if the median lag
  ≤ 1.0 h and ≥ 50% of days within ±1.5 h. Script `31_`; kept list
  `docs/team/adama/nearby_keep_nov2026.json`. 112 of 124 kept; dropped: the three
  Dutch offshore helipads (peak hours earlier), KHAF (ocean side of the hills,
  −3 h), KBUR (+2 h, behind the mountains), KTCM, CXVN, SBST, and three that miss
  by 2–5 minutes of reporting time (KHST, KJRB, KPWT).
- **Result (script `28_` with the kept list):** 66 signals, won 76%, **+3.8¢/share**
  bought 5 min later (unfiltered: 68, 78%, +6.7¢); at the signal minute +10.1¢
  (unfiltered +12.3¢). The filter removed 6 signals (5 won — three Amsterdam days
  fired by the helipads) and made 4 fire later at worse prices (Toronto 12:12 →
  16:00, +67¢ → +42¢). Early-peaking neighbours fire the rule earlier, and early
  is where the price is still good; the win rate barely changed.
- **Decision:** keep the original neighbour set. Note for later: the November
  audit says nothing about the sea-breeze months (re-run on July–September).
- **Status:** rejected (filter); the nearby signal stays pooled.

### R-2026-11-29g · Automated execution at METAR receipt (idea E): the aviationweather feed is too slow
- **Question (owner: test automated execution without money or cost):** could a bot
  that polls aviationweather.gov and buys NO on a bucket the new routine METAR just
  killed get stale prices? The Challenger asked for a free check before building
  the paper test.
- **Data:** every US bucket a routine METAR killed, 2–26 Nov (1,481; 0 won), the
  report's aviationweather `receiptTime`, and every trade in those markets
  (data-api v2 trades, second timestamps; no market hit the 1,000-trade cap).
  Script `30_`.
- **Result:** trades at an implied YES ≥ 5¢ — certain profit for whoever bought NO —
  by time relative to receipt: −600…−300 s 831 trades ($3,649); −300…−120 s 541
  ($3,015); −120…−60 s 169 ($1,029); −60…−30 s 47 ($476); −30…0 s 11 ($527);
  **after receipt: 0–60 s none; 60–120 s one trade of 2 shares; nothing after.**
  The median report reaches aviationweather 3.5 min after its observation; the
  stale prices are all taken in those minutes, by a handful of wallets — they
  read the report before aviationweather publishes it (or trade the trend before
  the observation).
- **Decision:** the paper test as designed (30 s poll on aviationweather) would
  record ~0 — **not built**. The edge belongs to whoever has the fastest feed. Open:
  is any public feed faster than aviationweather (NOAA's station files on
  tgftp — refused by these sessions' proxy; it can only be measured from the
  bot's server, log-only)?
  → **Measured in R-2026-12-19b:** tgftp is never slower and is 0.5–2 min
  faster at half the stations, but the fast wallets are faster still.
- **Status:** rejected (aviationweather-based); faster-feed probe closed by
  R-2026-12-19b.

### R-2026-11-29f · Which cities does the nearby signal help? Upwind fronts. The 5-minute feed's latency
- **Nearby signal by city** (script `28_`): the bot's rule replayed on November with
  the rules' reading (routine METAR), first firing per city-day, bought 5 min later
  at the mid − 2¢: **68 signals on 24 cities, won 78% at a 0.69 mid, +6.7¢/share
  (t 0.98)**; at the signal minute +12.3¢ (t 1.88) — speed matters even here.
  Halves: 2–13 Nov +17.2¢ (n 24), 14–26 Nov +1.0¢ (n 44). A pre-registered
  physical split (neighbours within 60 m elevation and 20 km sea distance) did not
  separate (+7.6 vs +7.2¢). Per city 1–5 signals; half-1 vs half-2 rank
  correlation +0.21 (13 cities; §4 found 0.0 on Jul–Nov). **Proving one city on its
  own needs ~230 signals at +7¢ (~7 years at November's rate)** — cities must be
  chosen by physics or pooled, not picked by their own results. Descriptively
  (not evidence): Amsterdam 5/5, Istanbul 5/5, Mexico City 4/4, Buenos Aires 3/3
  won; New York 0/2, Seattle 2/4, Madrid 3/5.
- **Upwind cold fronts (idea A, script `29_`):** stations 60–200 km W–N picked
  systematically; 15 front passages before the settlement station in November.
  The market already had them: the bucket holding the max won 7/15 at a mean mid
  of 0.49 (−4.7¢, t −0.89); in 13 of 15 cases it was already priced ≤0.03 or
  ≥0.83. **Rejected** — fronts are forecast days ahead.
- **5-minute readings (idea C):** a 75-minute latency log (29.11, 6 US stations):
  api.weather.gov publishes the 5-minute readings **13–30 minutes after** their
  time, in batches — after the routine METAR is already on aviationweather
  (2.7–3.3 min after observation). **Rejected** for real time; aviationweather is
  the fastest public feed found.
- **Status:** nearby — keep the live paper test running and judge pooled; A and C
  rejected.

### R-2026-11-29e · The team's money ideas, ranked and first tests
- **Why:** the owner asked for ways to make money, not reasons the bot can't. Each
  member proposed two ideas from their field; the Challenger ranked them.
- **Ideas and status:**
  - **A. Upwind cold fronts** (Adama) — stations 60–200 km upwind see a front
    1.5–4 h before the settlement station; after it the day's high is the pre-front
    value. Hours of warning = tradable by hand. *Not tested yet*; 3–8 fronts per
    city in November. Adama measured that the market already prices sea-breeze
    caps, night highs and morning wind regimes at hourly resolution.
  - **B. ECMWF release window** (Forecaster, Trader) — script `26_`: on the day
    before the event, buying in the direction of a ≥3¢ move around each release
    (07:20/13:30/19:40/01:20 UTC) and holding: +0.1 to +1.1¢ after a 2¢ half-spread
    at +1…+60 min (t ≤ 0.62; 642 moves, 378 markets); **the halves flip sign**
    (−3 to −4¢ on 2–13 Nov, +3.6 to +4.4¢ on 14–26 Nov); placebo (+3 h) ≈ 0.
    **Noise** as a price-following rule. Untested: following the new run's
    *forecast* (needs model data the cloud sessions cannot reach).
  - **C. The station's 5-minute readings before the METAR** (Forecaster, Mr. Mispar)
    — script `25_`, 11 US cities 22–28 Nov: with a 1°F margin 123 calls, 0 buckets
    won, median 33 min before the METAR, but the market had mostly priced them
    already (YES mid 1.23¢ at +2 min; 7 calls ≥5¢, ~+13¢ each). Without the margin
    216 calls, 6 won. **Whether api.weather.gov publishes those readings in time is
    being measured** (the Referee saw the newest reading an hour old).
  - **D. Limit orders instead of crossing** (Trader) — taking costs ~3¢ a share on
    the event day; a bid at the best price filled ~37% within 60 min and lost only
    0.4–0.9¢. Combined with Mr. Mispar's "NO above the routine max at the peak
    hour" (+1.80¢ at the mid, t 2.56, picked from ~60 cells), script `27_`: at the
    pre-registered 60 min +1.94¢ per fill (t 1.63), second half +0.90¢ — **fails the
    bar**; at 30 min +3.47¢ (t 2.42), second half t 1.18. **Not proven**; a forward
    paper test would decide in 3–5 weeks.
  - **E. Speed at METAR receipt** (Referee) — US reports reach aviationweather
    3–4.5 min after observation; the market reprices at receipt (dead buckets 2.21¢
    a minute before receipt, 0.10¢ two minutes after; 104 of 1,431 still ~25.6¢ a
    minute before). The largest measured mispricing, but **only an automated bot**
    can take it — an owner decision.
  - **F. Hong Kong rounding** (Referee) — HKO's one-decimal max on whole-degree
    buckets, rounding unstated; the 23:00 favourite lost 1/23 HK days vs 3/1,142
    elsewhere. Needs HKO's Daily Extract (blocked from these sessions).
- **Also measured (nulls):** no arbitrage across all buckets (YES asks sum to a
  median 1.147; bids > 1.02 in 0.07% of snapshots); resting orders 5–20¢ away lose
  (fills are news); regime persistence, low-volume cities, the running-max bucket
  before the peak, and the end of day are all priced.
- **Status:** open — A and C next; D and the nearby signal as forward paper tests
  with limit orders need the owner's approval (bot code).

### R-2026-11-29d · Post-mortem: two lost manual trades from Real-track alerts
- **Trades:** Mexico City 27.11 NO 13°C, paid 87¢ (the alert, 08:08 local, was 78¢;
  the fill was most likely before it — YES 13 was ≤0.15 only until 07:30 local);
  Wuhan 29.11 NO 22°C, paid 79¢ (the alert, 00:02 local, was 67¢ with a 9¢
  spread; the fill fits only a 9-minute dip at 13:15–13:23 local). Both lost
  (settled 13°C; 22°C reached at 15:00 local). Tool: `docs/team/postmortem/asof_timeline.py`.
- **Weather (Forecaster):** Mexico City — overcast cold change after warm days;
  9–11°C overnight under BKN015/OVC080, peak 13°C at 10:45–12:47 before rain. 13°C
  was a central bucket (≈25–30% at the alert, market 23%), not a tail. Wuhan — a
  clear-sky warming curve (+2°C/h, then +1°C/h); at 13:18 local (20°C, 1–2 h to
  the peak) 22°C was ≈35–45% likely, the market said ~27%, the bot 4%.
- **Numbers (Mr. Mispar):** at the prices paid the bets won ~86% and ~74.5%;
  losing both ≈2.7%. The Real track's "95–96%" won 23/30 = 76.7% [59, 88] at a
  70.9¢ ask; Brier — mid 0.206, the bot's confidence 0.292 (worse than the price);
  the bot-minus-market gap predicts nothing beyond the price (slope t −0.75).
  Knowing whether Real-track ≥70¢ makes money needs ~3,300 bets (11–14 months);
  the shadow test (R-2026-11-27b, −1.7¢) already answered it. Scripts `23_`, `24_`.
- **Execution (Trader):** Mexico paid 0–2¢ over the mid (if before the alert);
  Wuhan 4.5–7.5¢ over the mid, into a short spike across a 9¢ book. The Real track
  also bought NO 13, 14 and 15°C in Mexico City the same day — one bet on "outside
  13–15" costing 35¢ to win 65¢, priced at 31% by the market; it lost 35¢ a set.
  Fee per the published formula would be ~0.1¢/share (not verified).
- **Verdicts:** Mexico City — *bad luck on a bet with no edge* (trusting the 95%
  was the process error). Wuhan — *bad execution* (−4.5 to −7.5¢ a share paid over
  the mid; the loss itself was ordinary). Both: the bot's 4–5% for the losing
  bucket was its inflated floor (§1 item 4), not a forecast.
- **Proposed owner rules (not adopted; each with its check):** limit ≤ mid + 2¢ and
  never cross a spread > 4¢; wait 10 min after a 10pp move (extrapolated from
  §1 item 7 — to test); size a city-day by its worst case (a ladder of k NO bets
  is one bet), ≤1% of bankroll; no same-day NO before the city's usual peak (#127,
  guard recorded but off — re-test on November).
- **Status:** closed (post-mortem); rules open for the owner.

### R-2026-11-29c · Three more members; fees on every temperature market; two new cities
- **Team:** the Forecaster (models, timing — Adama keeps *where*), the Trader
  (execution and risk) and the Referee (rules and settlement, with a rules check)
  added; trade post-mortems became a procedure with an as-of timeline tool
  (`docs/team/postmortem/`), not a member (Challenger C-2026-11-29b).
- **Fees (Gamma, 29.11):** all 1,540 open temperature markets — and the closed
  6.11 ones — have `feesEnabled: true`, `feeType: weather_fees`,
  `feeSchedule {rate: 0.01, exponent: 1, takerOnly: true, rebateRate: 0.25}`. The
  formula in cents per share is **not verified**; no research so far subtracted
  fees and the bot has no notion of them, so every "after the half-spread" number
  here is slightly optimistic. Open — the Trader's first question.
- **Rules check baseline (29.11):** 51 cities with open markets, 5 wordings: 37 °C and
  11 °F routine-METAR cities (as R-2026-11-28b), Hong Kong (HKO), and two new
  cities **Jinan (ZSJN) and Zhengzhou (ZHCC), settled on Wunderground** — the bot
  has neither. (`docs/team/referee/check_rules.py`.)
- **Status:** adopted (team); fees and the new cities open.

### R-2026-11-28c · The team
- **What:** specialist subagents with the main session as manager
  (`docs/team/README.md`): **Adama** (geography; measured station table for all 49
  settlement stations and 110 neighbours, plus per-station terrain notes marked
  "not measured"), **Mr. Mispar** (statistics; `docs/team/mispar/stats_toolkit.py`,
  self-checked, and the evidence standard `methods.md`), **the Challenger**
  (attack playbook built from this file, and a log of challenges and outcomes),
  alongside the scheduled Researcher.
- **Status:** adopted (research only; nothing trades).

### Smaller findings this phase
- **Clock "bug" (27.11):** Helsinki and Israel are both UTC+2 in winter; an alert at
  00:04 Helsinki was 00:04 Israel. Not a bug.
- **Real track flag bug (22.11):** "already held" fired when the regular bot bought
  the same bucket seconds later in the same run → now only positions opened
  before the signal; NO alerts now show NO bid/ask, not YES (#142).

---

## 4. Earlier history (May – mid-November 2026)

Recorded from the working notes kept before this file existed; the PR history
section below has the details and sources.

- **Database volume full (Railway, Nov):** recovered by moving to Pro and
  resizing to 10 GB; no data deleted. The owner is cost-sensitive (Railway
  ~$30+/month, driven by Postgres RAM).
- **Market behaviour:** calibrated at the mid; half-spread ~2–2.5¢ typically but
  ~7¢ median at signal moments and often 20–50¢; limit orders suffer adverse
  selection. Taker strategies were killed by the spread.
- **Stage 2 "confident buy" and model-vs-market approaches lose** — the market is
  better informed.
- **Shadow study (by time to close):** the bot's daily model's top bucket wins
  26%→31% as the event nears (Brier 0.075→0.071); the market favourite 33% → 44%
  → 47% → 50% → 61% → 98% at close (Brier 0.079 → 0.002).
- **Settlement:** with the right station, METAR (hourly + SPECI, rounding not
  truncation) matched the settled bucket on 98.7% of days. The earlier 21% US
  mismatch came from four wrong stations — fixed to KLGA, KHOU, KBKF, KDAL. Hong
  Kong settles on HKO headquarters while the bot reads VHHH (15% match) — open.
- **Nearby stations:** the market lags neighbours by ~10–30 min. Rule (≥2
  neighbours, ≥60% ≥1°F below their own high, mid 30–85¢, after the city's usual
  peak) + fair-value buy (ask ≤ fair − 2¢): **+8.4¢ out of sample (t=3.24, ~3.5 a
  day) on historical mids**; real asks at signal moments are often wide. 116 of
  134 neighbours useful in both periods. City-level results do not persist (rank
  correlation 0.0). Live paper test since #135–#140; judge at ~30 settled
  buyable signals.
- **Look-ahead mistake (twice)** — see §2.

### The full history

[`research/history-may-nov-2026.md`](research/history-may-nov-2026.md) holds every
finding and rule-with-a-reason from PRs #1–#145 and from measured comments in
`app/`, by topic, with sources; the incidents table; what was tried and reverted;
a month-by-month timeline. It was extracted automatically on 2026-11-28; 26 key
numbers were checked against the PR text and all matched.

### Conflicts in the record, and what we know about them

From the list at the end of the history file, the ones that matter for trading:

1. **Settlement source.** Guards from June–September assume Wunderground; since
   October Polymarket resolves on weather.gov (#129, #133). Which guards still
   rest on the old premise has not been checked. **Open — worth doing first.**
2. **Settlement stations.** The history shows New York moving KLGA → KNYC (#15)
   and Dallas to the city centre (#28), while `app/nearby/stations.py` keys New
   York as KLGA and Dallas as KDAL. The November analysis resolved this: the 21%
   US METAR mismatch (#133) came from four stations that did not match the
   weather.gov rules; with the rules' stations (KLGA, KHOU, KBKF, KDAL) METAR
   matched the settled bucket on 98.7% of days (#135). `app/utils/seed.py` still
   says KNYC — the seed is stale; the live city rows are what count.
3. **Wunderground vs METAR, which runs warmer:** #72 says WU is 1–2°F warmer; #74
   and #81 say METAR runs 2–4°F above WU. Probably daily highs vs intraday spikes;
   never reconciled. Moot for settlement after #129, still used by the bias.
4. **Removed without a record:** the same-day METAR running-max override and the
   0.289°F discretisation σ (#41) are no longer in `app/`, and no PR says why.
