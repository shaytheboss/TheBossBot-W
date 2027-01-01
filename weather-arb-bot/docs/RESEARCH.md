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
   smaller than that. (R-2026-11-27f; §4)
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
   right far more often. (R-2026-11-30a, c)
4. **The bot's stated confidence is inflated:** "91–92%" won 74%, "95–96%" 78%,
   "97%" 83% (same day); live Real track "~93%" won 66%. A NO at "97%" is just
   the 3% probability floor. (R-2026-11-21a, R-2026-11-27a, R-2026-11-27h)
5. **Same-day ≥91% looked profitable on May–Nov positions (+3.0¢, t=2.39) but did
   not hold up:** live it made −1.6¢ (107 settled), and on November's shadow
   data the same rule made −1.7¢. (R-2026-11-21a → 27a → 27b)
6. **The money in these markets is made by speed and automation.** The most
   profitable consistent wallet is a bot that buys within ~1 minute of each new
   ECMWF run; another buys NO on buckets already ruled out by the measured
   temperature at 90–97¢ and won 179/179. Copying them an hour later earned
   nothing in the second half of November. (R-2026-11-27g)
   December: the same method (one operator on two accounts, moving the price
   within a minute, profit on NO 1–2 days ahead) plus resting quotes. (R-2026-12-22a)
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
    November (t 7.9) — but no free live source of it exists. Nothing is left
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

### R-2027-01-01-researcher · Wallet study: the Mich43l copy window closes one day after it opened
- **Question:** scheduled run — does the copy result of R-2026-12-31-researcher hold?
- **Data and method:** `research/reports/2027-01-01-wallets.md`, script `20_researcher_wallets.py`, 14 days from 18.12, top 20 wallets; 13 of 14 days shared with the 31.12 run.
- **Copy, Mich43l:** +1 h +6.86¢ (t 1.07), +3 h +5.46¢ (t 0.86), against +17.49¢ (t 2.04) and +16.86¢ (t 2.02) on 31.12. The other three wallets are between −2.15¢ and +1.42¢, |t| < 0.4.
- **Wallets:** Mich43l still meets the consistency rule (+$20,015 on $65,124, 30.7%, 5210 buys, halves $992 / $19,023; almost all recent). 0xeb1b3e… falls just under the 5% line (4.96%, halves $6,655 / $3,573), method unchanged.
- **Decision:** no copy rule. The t > 2 reading did not survive a one-day shift of the window. §1 is unchanged.
- **Status:** watch. The frozen rule (its taker buys after 31.12, at +1 h) is still to be scored; there is not enough new data yet.

### R-2026-12-31-researcher · Wallet study: Mich43l, a marginal new consistent winner; its copy test crosses t 2 for the first time
- **Data:** `research/reports/2026-12-31-wallets.md` — top 20 weather wallets by month P&L, temperature trades 17–31 Dec (14 days), maker and taker fills.
- **Result:** Mich43l meets the consistency rule: +$11,235 on $52,949 (21.2%, 4641 buys), halves $266 / $10,970, so nearly all of it is recent. Buys mostly 1 day ahead, 66% in bursts, 59% YES at 38.9¢ on average, 83% taker. 0xeb1b3e… stays consistent (6.7%, halves $9,558 / $3,982), method unchanged.
- **Copy, Mich43l:** +1 h +17.49¢ (t 2.04), +3 h +16.86¢ (t 2.02), after a 2¢ half-spread. The same test gave +6.71¢ (t 1.59) on 27.12 and −0.37¢ (t −0.09) on 29.12, on windows that mostly overlap. Best of four wallets tested; the other three are between −3.35¢ and −0.58¢, |t| < 1.
- **Reading:** a candidate, not an edge. t is barely over 2, before any allowance for four wallets and a repeat every two days. §1 item 6 is unchanged.
- **Status:** watch; nothing to act on. Next: score the frozen rule (copy its taker buys at +1 h) only on buys made after 31.12, also equal-weighted and without its three best events.

### R-2026-12-22b · Do the winners hold to the end? And a resting buy at their price
- **Question (owner):** after buying, do they hold to settlement or exit on a trigger? If I rest a limit buy at the price they paid (it fills only sometimes), do I make money?
- **Data:** the fills of R-2026-12-22a plus their `/activity` (MERGE, REDEEM, CONVERSION); the full market tape (`/trades?condition=…&taker_only=false`) of 259 + 278 markets. Script `research/scripts/46_wallet_exits_and_limit_copy.py`.
- **Exits, the operator (0xeb1b3e… + 0x65f722…):** no exit trigger. Of 646k shares bought in positions opened in the window, **69.7% held to settlement**, 27.3% merged (YES + NO bought for 97.4¢ a pair → 2.6¢ locked; the maker book), **3.0% sold**. The sales are resting asks at about the buy price (median −0.3¢, 49% above / 46% below), 18 h after the buy; holding them would have made $1,224 more. No stop-loss and no take-profit.
- **Exits, 0x51dbdd… (market maker):** turns its inventory over. 13.4% held, 50.9% merged (98.9¢ a pair → 1.1¢), 35.7% sold. Resting asks (58% of sold shares) at a median +7.1¢ over its buy: take-profit, +$8,210. Hitting the bid (42%) at a median +3.2¢, 38% below the buy: some stop-loss, +$1,716 vs buy, and holding would have done $985 better.
- **Limit buy at their average price, operator, 300 sampled taker buys** (fills when the tape prints the token strictly below L, "sure", or at L, "optimistic"; no fee):
  - placed +1 / +10 / +60 min, valid 6 h: fills 63–72%, **+1.35 to +2.66¢** per filled share, **t 0.38–0.72**;
  - valid until the market closes: fills 91–92%, **+0.39 to +0.71¢**, t 0.13–0.23;
  - their own result on the same sample: +8.1% on $.
  - **The orders that never fill are the winners:** 23 of 300 never traded back to L after +1 min. All 23 won (+38.7¢ a share). The rest come back to L because the information turned against them, so the fills are adversely selected. A limit at their price keeps the losers and misses the winners.
- **Same test, 0x51dbdd…:** +1 min fills 84–94%, +0.7 to +2.3¢ (t ≤ 0.81); placed +10 min −1.5 to +0.7¢; +60 min **−3.5 to −5.3¢** (t −1.15 to −1.65).
- **Conclusion:** neither a market buy an hour later (R-2026-12-21-researcher) nor a resting buy at their price has a measurable edge. The best cell (+2.7¢, t 0.7) would need roughly 5,000 independent fills to tell from zero. With 14 days of data, sampled fills, and the queue at L ignored in "optimistic", **noise**.
- **Status:** rejected as a copy rule. The researcher script now counts maker fills (`taker_only=false`, split by role), closing the open item of R-2026-12-22a.

### R-2026-12-22a · The December winners up close: one fast operator on two accounts, and a market maker
- **Question (owner):** who are the wallets of R-2026-12-21-researcher, what exactly do they do, and why does copying them fail?
- **Data:** data-api v2 `/trades` for 0xeb1b3ef2729ab7be83e1337ec81f24467c7f87c0, 0x65f7226a82e093e5115e47ec2f4f7e733cd28b98 and 0x51dbdd2b19427dc8e88bb15a4046a38d8427f9b3 (no public names), 8–22 Dec, fetched **twice**: default and `taker_only=false`; 1-minute `/prices-history`; Gamma settlement (650 of 792 events settled). Script `research/scripts/45_wallet_deep_dive.py`.
- **Method finding:** `/trades?user=` returns **taker fills only** by default. The researcher script (`20_`) therefore misses every maker fill: 0xeb1b3e… 1,680 taker fills ($160k) vs 6,113 in all ($221k); 0x51dbdd… 12,050 vs 70,410. Its P&L, style and copy test describe the taker part only. **Fixed** in `20_` on 22.12 (R-2026-12-22b).
- **0xeb1b3e… and 0x65f722… are one operator.** Same 46 cities, same timing, same price profile, and **0 shared events** out of 332 and 356: every city-day goes to exactly one of the two, in irregular runs. Together: P&L $20.4k on $361k settled (5.7%) in 14 days; per-event t 2.80 (0xeb1b3e…) and 1.00 (0x65f722…).
  - **Taker side (~70% of $):** buys 1–2 days ahead (taker $ day 0/1/2: $10k / $74k / $76k), sweeps several price levels (86% of fills at a non-tick average price) and pays 2.3¢ over the price a minute before. The price **does not move before** them (−10 min: +0.55¢, t 1.25) and **has moved in their direction within a minute** (+5.1¢, t 7.9; +4.1¢ for 0x65f722…) and stays there (+60 min: +6.3¢, t 6.7; +5.2¢, t 8.8). They lead the price; they do not follow it.
  - The profit is on **NO**: NO at ~68¢ returned +11.8% / +6.8%; YES at ~39¢ +0.6% / −1.7%.
  - Timing: 41% / 37% of taker $ falls in the four ECMWF release windows (06:40–08:20, 12:40–13:59, 18:40–20:00, 00:40–01:59 UTC; 25% of the day), ~1.6× their share of time. Half is outside them, so they do not act on ECMWF alone. Returns by window swing from −21% to +22% on $9–17k each: too small to rank the models.
  - **Maker side (~30% of $):** resting bids filled ~2¢ under the price; bought both YES and NO in 342 of 868 markets and merged $75k back to cash. 0xeb1b3e… maker P&L $5.7k on $46.6k (t 2.82); 0x65f722… $1.9k on $42.1k (t 1.01). Liquidity rewards are small: ~$500 per account in 14 days.
- **0x51dbdd… is a market maker** that also takes: maker fills $280k at break-even ($268 on $214k settled, t 0.20); its profit is the taker side, $3.7k on $81k (t 3.23), mostly on the event day. Its taker buys come **after** a move (−10 min: +1.7¢, t 2.7) and nothing follows (+60 min +1.0¢, t 0.6): momentum, not information. Rebates $138, rewards $852.
- **Why copying fails:** for the operator, the whole move happens within a minute of its fill and it has taken the cheap levels. A follower at +1 h pays ~6¢ more than it did, roughly its whole edge (copy +1 h −0.78¢ and +0.42¢, R-2026-12-21-researcher). The maker part cannot be copied from the trade feed at all. 0x51dbdd…'s taker edge rests on its own quotes and inventory.
- **What they "cracked":** speed on the forecast itself, not the price. R-2026-11-29e-B rejected following the *price* move at release (noise). These wallets move first, all 46 cities, 1–2 days ahead, mostly against buckets (NO). This matches "Untested: following the new run's *forecast*" there. Same profile as WrongBy1Degree in November (R-2026-11-27g); a new operator, same method.
- **Limits:** 14 days; price paths on 63–150 sampled fills per role; maker/taker inferred from the `taker_only` flag; negRisk CONVERSIONs (≈340 per account) are not valued; the 1-minute series is the v2 price, not checked to be the mid.
- **Status:** recorded. Nothing changes in the bot. Next, if pursued: measure how far the price is from a fresh ECMWF run's bucket probabilities in the first minutes after release. Needs model data at release time, which these cloud sessions could not reach before.

### R-2026-12-21-researcher · Wallet study: three consistent winners, copy window measured again — closed
- **Data:** `research/reports/2026-12-21-wallets.md` — top 20 weather wallets by month P&L, temperature trades 7–21 Dec (14 days). The copy test runs again (it failed on 19.12).
- **Result:** three wallets meet the consistency rule: 0xeb1b3e… +$9,153 (6.0%, 1438 buys, halves $382 / $8,772) and 0x65f722… +$7,882 (5.8%, 1367 buys, halves $6,923 / $958) — same profile, buy 1–2 days ahead in bursts at ~07:00 and ~13:00 UTC (model releases); and new 0x51DBDd… +$4,328 (9.8%, 5844 buys, halves $2,180 / $2,148), a bot that trades on the event day and sells 34% of the time.
- **Copy +1 h:** +0.42c (t 0.11), −0.78c (t −0.24), −0.92c (t −0.30) — not significant; UltimaWe4pon −9.23c (t −2.08). The window stays closed, as §1 item 6.
- **Status:** recorded; nothing to act on.

### R-2026-12-19-researcher · Wallet study: new list, one marginal consistent winner, copy test broken
- **Data:** `research/reports/2026-12-19-wallets.md` — top 20 weather wallets by month P&L, temperature trades 5–19 Dec (14 days).
- **Result:** the November winners (WrongBy1Degree, 0x9506…) are out of the top 20. One wallet meets the consistency rule: Weather-Guru, 918 buys, +$1,488 (5.3%), both halves positive, buys 1–2 days ahead, not bot-like. Larger wallets 0xeb1b3e… (3.8%) and 0x65f722… (2.6%) buy 1–2 days ahead at model-release hours. "NO near 99¢" wallets ~0% again.
- **Copy test not measured:** CLOB `prices-history` returns HTTP 410 ("retired", moved to data-api v2 `/prices-history`); `20_researcher_wallets.py` `mid_after` must be ported before the copy window can be checked again.
- **Status:** recorded; script fix done by 21.12 (copy test ran in R-2026-12-21-researcher).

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
- **Status:** pre-registered; data downloading.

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
- **Status:** rejected (aviationweather-based); faster-feed probe open.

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
