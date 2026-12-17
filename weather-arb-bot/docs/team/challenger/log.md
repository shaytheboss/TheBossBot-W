# Challenge log

One entry per challenge. Add the outcome when it is known, and say whether the
Challenger was right — that is how the playbook improves.

Format:

```
### C-<date>-<letter> · <plan in a few words>
- Plan: …
- Main objections (severity): …
- Verdict: survives / survives with conditions / needs a test first / drop it
- Outcome (later): … — Challenger right / wrong / partly
```

---

### C-2026-11-28a · Routine-only daily max; no SPECI strategy; London/Denver audit
- Plan: (1) the bot's daily max counts routine METARs only; (2) no SPECI trading
  strategy; (3) check London (EGLC) and Denver (KDEN) in the station audit.
- Main objections: locks run through Wunderground's high, which may include SPECI,
  so a METAR-only fix may not change lock decisions (serious); the daily max is
  computed in ≥5 places — filter the max queries only, not the parser or the
  nearby job (serious); polling only the latest report can lose a routine report
  behind a quick SPECI (minor); +1-minute "edges" are look-ahead (minor); item 3 is
  probably worth more than item 1, and the bias resets on a station switch.
- Verdict: **survives with conditions** — item 3 first, with bias backfill; item 1
  only after checking WU on one of the 7 days, with one shared filter, `hours=2`,
  and a flow test replaying Chicago 6.11 (no lock) plus the failure case; item 2
  parked. Manager's check of the Challenger's cheapest test: halves flip sign
  with and without Mexico City → item 2 parked.
- Outcome (later): —

### C-2026-11-28b · Fill-only seed, migration 036 for four stations, add Moscow
- Plan: seed stops overwriting station fields; seed values corrected; one-time
  guarded migration for New York, Houston, Dallas, London (+ Lucknow "ICAO");
  Moscow added.
- Main objections: London has no EGLC history — bias default and an empty running
  max on deploy day (serious, temporary); Moscow should start blacklisted with
  intraday off — most SPECIs, no history (serious, partly speculative); possible
  exit alerts on open positions after the switch; nearby paper test changes cities
  at deploy; a URL already on the new station would be replaced by the short form;
  a meaningless `count("EGLL") == 0` test.
- Verdict: **survives with conditions** — Moscow blacklisted + intraday off;
  deploy at London night or warn; keep URLs already on the new station; fix the
  test; note the deploy time.
- Manager's actions: all conditions applied (Moscow flags; URL kept when already
  on the new station, London given the seed's London City URL; tests use the
  fixture's stations). Cheapest test run: UUWW SPECI raised the daily max on 0/25
  November days. EGLC backfill not built — the owner is told instead.
- Outcome (later): —

### C-2026-11-29a · Settlement-true running max (routine METAR, WU reference only)
- Plan: routine-only filter on every daily-max reader; collector stores every
  report of the last 2 h; routine METAR is the official running max, WU never
  raises it; (3b) make locks from it hard.
- Main objections: a hard lock only clears the buy filters when the market
  disagrees — i.e. when the bot is likely wrong (correct locks trade at ~0.3¢;
  upside ~0, downside 70–88¢) (serious); Hong Kong reads VHHH, not HKO (fatal for
  hard locks there); the `wu_confirmed` field changes meaning in stored data; the
  collector's extra inserts (~55k conflicting inserts a day, few new rows).
- Verdict: **survives with conditions** — build 1, 2, 3a; keep locks soft (or hard
  only per audited city after a replay on the bot's own stored METARs).
- Manager's actions: built 1, 2, 3a; locks kept soft (`wu_confirmed` always
  False); one multi-row insert per poll, newest report chosen by time; tests on
  the real detector. Not done: check B (replay on the bot's stored METARs) — needs
  the production database.
- Outcome (later): —

### C-2026-11-29b · Bias anchor; the roster
- **A. Re-anchor the overall bias on the routine METAR (WU as fallback).**
  Objections: the WU "anchor" is a regex on a scraped page, UTC-dated, sign
  unknown — drop it rather than keep it as a fallback (serious); the fallback
  would feed London EGLL-era data (serious, temporary); `bias_f or 1.5` turns a
  zero bias into 1.5 (minor). Verdict: survives with conditions. Manager: WU path
  removed, `overall_bias_f` helper, London on the default until ~4.12 (owner told).
- **B. New members (Forecaster, Trader, Referee, Detective).** Verdict: survives
  with conditions — add the Trader (owning risk) and the Referee (scheduled check
  + on call, owns "which station settles" and data-source quality); the
  Forecaster only with a written boundary against Adama (where vs when/models);
  the Detective as an as-of timeline script + checklist, not an agent; post-mortem
  winning trades too, as a control.
- Outcome (later): —

### C-2026-11-29c · Receipt paper test (automated execution, idea E)
- Plan: a 30 s aviationweather poller recording virtual NO buys on newly dead
  buckets at the live book.
- Objections: register in app/main.py; measure latency from receipt, not obs;
  filter "lowest temperature" markets, Hong Kong and wrong stations; prime after
  restarts and flag stale events; short timeouts; depth; headline only tradable
  US events — and first a free kill-test on trade timestamps.
- Verdict: survives with conditions, kill-test first.
- Outcome: the kill-test killed it — 0 stale trades after receipt in 1,481 events;
  all were taken before aviationweather had the report (R-2026-11-29g). Not built.
  **Challenger right** — the cheapest test saved a build.

### C-2026-11-29d · The one-minute sensor gap (+13¢) and looking for live feeds abroad
- Plan: record the US archive result (sensor crosses ~40 min before the report,
  +13¢/share at the mid); look for free official sub-hourly airport feeds abroad
  (needs new hosts for the cloud sessions), test each one's archive, then a live
  latency log, then a paper alert.
- Main objections: the +13¢ survived all six attacks (clock shift, report race,
  hindsight, stale mids, fat tails, script 25) — mid-price, archive-only, untradeable
  in the US (no live feed). The plan: half-hourly reports abroad halve the window
  (serious); Amsterdam, Tokyo, Taipei already reprice before the report (serious);
  a national mast is not the METAR sensor and resolution decides everything
  (serious, testable); Hong Kong has no report gap (fatal there); thin books and
  manual speed (serious).
- Verdict: **survives with conditions** — record now; before asking for hosts,
  run the free "does the price wait for the report" check on all killed buckets;
  drop Hong Kong; Munich first, Tokyo and Amsterdam last; a city needs a ≥ 95%
  match with the METAR, the archive test and a ≥ 10 min live lead before any alert.
- Manager's actions: check run (script `35_`) — waits in Munich, London, Madrid,
  Tel Aviv, Istanbul, Ankara, Moscow, Singapore, Kuala Lumpur, Mexico City …;
  falls before the report in Amsterdam, Tokyo, Taipei, São Paulo, Panama, Jeddah.
  Candidates kept: Munich (DWD), Singapore (NEA), then Tel Aviv, Madrid (free keys).
- Outcome: Munich failed the match (89.6%) and the delay (30–55 min); Singapore was
  fast (~3.5 min) but a different instrument (63–65% match) with no edge; Tel Aviv
  has no IMS station at the airport (R-2026-11-29j). **Challenger right** on point 9 (a national mast is not the
  METAR sensor) — the match test was the cheap filter.

### C-2026-11-30a · The null on the owner's morning-model idea — was the test fair to it?
- Plan: record that "the model that tracks this morning best → today's max" makes
  no money (R-2026-11-30a) and tell the owner.
- Main objections: "near coin flip" is wrong — the pre-check is +0.07 (t 4.4) at
  10:00 and +0.135 (t 10.4) at 11:00 (serious, write-up); the literal version was
  judged against the 7-model mean, not a single model — against a random single
  model the morning-best pick is better by 0.09 / 0.12 °C (serious, write-up); the
  gain is diluted by days when the models agree (minor); a thin morning window at
  10:00 (minor). Not unfair: stale runs, mid + 2¢, pooled σ.
- Verdict: **drop it as a trading rule**; fix the two write-up lines. Nothing cheap
  left; only a forward month with fresher runs on high-spread days (C2 > +2¢),
  not recommended given §1 item 3.
- Manager's actions: re-ran the Challenger's script, numbers reproduced; both
  write-up fixes applied; its "+1.9¢ upper bound" is C2's on high-spread days at
  11:00, not the trades' (those have a ~2¢ standard error) — recorded as such.
- Outcome (later): —

### C-2026-11-30b · Nearby tab: show the ask's move after a signal, not the mid's
- Plan (owner approved): store the best ask 10 / 30 min after the signal from the
  same book read as the mid (migration 037), show "Ask +10m / +30m" and the card
  from it; old rows "—".
- Main objections: the card is rebuilt in the browser from row keys — renaming
  only the API would show "—" silently (serious); the new card starts from zero
  — show n and "too early to judge" (serious); "the signal was ahead" claims too
  much — a favourite's ask drifts up anyway (minor); script `40_` reads the old
  CSV header, and keep the mid's move for research (minor); follow-ups need a
  two-sided book, so a bucket whose asks were all taken stays NULL (minor,
  speculative — needs the production database to count).
- Verdict: **survives with conditions.**
- Manager's actions: all applied — card from `ask_move_*` in the browser with n,
  tooltip "+ = buying later would have cost more", `40_` reads both headers,
  `mid_move_*` kept in the JSON; a static test that the screen never reads the
  mid. Not done: the NULL-follow-up count (production only); "won − ask_10"
  (result if bought 10 min late) left as an option.
- Outcome (later): —

### C-2026-12-01a · Real track: no signal before 08:00 local (a Settings-tab hour)
- Plan: the owner's go, 1.12 — `realtrack_start_local_hour` (default 8); a signal
  before the hour is not noted, so the bucket can still be bought from the hour;
  "who is right" from the shadow study, no new database writes (R-2026-12-01c).
- Main objections (severity): 08:00 itself was never replayed — only 06 and 09
  (serious, free); live rows will not settle it soon — the paired replay (start
  00 vs 08 on the same buckets) is the only clean comparison, and needs ~700
  "never again" buckets, ~4 months (serious, about the claim); the shadow study
  keeps 45 days — export monthly (serious); the hourly replay understates how
  often a bucket re-qualifies (minor); the rule line said "same day" even with
  days ahead > 0 (minor); the record mixes before/after (minor).
- Verdict: **survives with conditions.**
- Manager's actions: 08:00 replayed (−1.0¢ vs −0.8¢ from midnight, 31% fewer
  buys); the rule line built from the settings ("up to 1 day ahead", "from 08:00
  local", nothing when 0), tested; the owner told it takes months and to
  download the shadow CSV monthly; judge from the deploy date.
- Outcome (later): —

### C-2026-12-16a · The ASOS voice reading (whole °C, every minute) as a faster source
- **Claim:** the manager simulated the voice reading by rounding the one-minute
  value. With `34_` unchanged, Nov margin 0 made +11.9¢ at +5 min (t 7.05), and
  27.11–8.12 margin 1 made +16.4¢ (n 43).
- **Main objections (severity):**
  - **Serious:** the reported temperature is the 5-minute mean (it matches the
    METAR in 99.9% vs 90.5%), so the simulation fired about 2 min early.
    - Faithful version: Nov +7.2¢ (t 4.5); out of sample +4.0¢ (t 1.3) at
      margin 0 and +7.4¢ (t 1.7, n 32) at margin 1.
  - **Serious, new:** someone already trades the reported value. The mid is
    flat to +2 min, then falls 3–6¢ by +5, at every minute of the 5-minute
    cycle.
    - After 3¢ over the mid, the edge is +8.5¢ at +2 min out of sample and
      +1.0¢ at +5.
  - **Serious, ethical:** entering by +3 min means automated calls to a
    pilots' safety line every minute. This is a non-starter on single-line
    fields.
  - **Minor:**
    - the headline was the best of ~24 cells;
    - the transform was stricter than "proves dead";
    - Houston and San Francisco were negative out of sample.
- **Verdict:** needs a test first. As a phone-based trade, effectively not viable.
- **Manager's actions:**
  - recorded with the faithful numbers (R-2026-12-16b);
  - first-pass script kept but marked superseded;
  - R-2026-12-10a's "nobody trades on the sensor" corrected;
  - **phone polling ruled out on ethical grounds**, regardless of line count;
  - the 9–31.12 data-only check left optional.
- **Outcome (later):** —

### C-2026-12-17a · A Windy watch-list per settlement airport
- **Plan:** a list of the nearest geographically similar Windy stations, for the
  owner to read next to the METAR. Built from 7 days of station-vs-METAR
  comparison (R-2026-12-17c).
- **Main objections, all serious:**
  - **Already tried with better stations:** US stations at sd 0.39–0.53 made
    −0.3¢ (R-2026-12-17b).
  - **Accurate is not useful:** the first crossing picks the station's error.
  - **The readings are 6–18 min old,** and the price already moves before the
    report in Amsterdam, Tokyo and Taipei.
  - **The 7 days flatter the list:**
    - the offsets were fitted and scored on the same week;
    - the passing stations are the best of 46;
    - the week was quiet weather.
  - **It can hurt by adding confidence** to manual buys (speculative).
- **Verdict:** needs a test first.
- **Conditions for handing it over:**
  - no US, Amsterdam, Tokyo or Taipei;
  - a second week must confirm each station;
  - show the offset, interval and delay;
  - a "not a buy signal" header;
  - never a reason to buy bigger or pay more than the mid + 2¢;
  - read by hand only.
- **Manager's actions:**
  - delivered as a brake-only list with the header, the tiers, the offsets and
    the price-already-moves notes;
  - the US and Amsterdam rows are kept, but marked;
  - the second-week check needs the key saved as a network secret (asked of
    the owner);
  - the Real-track test waits for a fresh CSV.
- **Outcome (later):** —
