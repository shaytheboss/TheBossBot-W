# Windy watch-list — what each member said (17.12.2026)

The members' reports, condensed by the main session (members return text only).
The full decision is RESEARCH.md R-2026-12-17c; the list is
`../research/windy-watchlist-2026-12-17.md`.

- **Adama (terrain):**
  - Picks per field: EHAM Ter Aar / Holendrecht; EPWA DataLogger; EFHK
    Jupperinranta; KAUS Pecan Springs; KLGA Astoria; KMIA Galloway Glen; KORD
    Wheaton; KSEA Des Moines; LEMD Rivas; LIMC Solbiate Olona; NZWN Petone;
    SAEZ wh2900.
  - Rejected: roofs (CatHaus 100 m, scwdallas 25 m, KGAATLAN403 118 m, Xizhi
    50 m, Thomson 60 m), hill and slope sites, and seaward sites at coastal
    fields.
  - At fields with no station, the site to look for. Examples: KATL Piedmont,
    280–320 m; KLAX coastal plain 3–6 km inland; LLBG orchards 10–18 km
    inland; EDDM Erdinger Moos; LTAC steppe at 900–1,000 m.
- **Forecaster (weather):**
  - Lead only when upwind of an air-mass change.
  - Upwind stations: EFHK and EHAM to the W and NW; SEA Des Moines ahead of
    the SW marine push; LLBG coast 1–2 h ahead of the sea breeze (Apr–Oct);
    RJTT in the winter NW monsoon; SAEZ in NE flow.
  - No station to trust at the max hour: SFO, LAX, FACT, NZWN, RCSS, RPLL,
    LEMD, LIMC (winter), MIA (wet season).
- **Referee (rules and data):**
  - The 48 ICAOs match the rules on 17.12 (134 events, unchanged since 29.11).
  - The comparison is fair (SPECI excluded, ms and K handled, ± 5 min fine).
  - Mark the 12 whole-°C stations and the 12 with agl copied from elevation;
    exclude the 4 mirrors by name.
  - A private station can indicate, never stand in for, the settled reading.
- **Mr. Mispar (statistics):**
  - Tiers ≤ 0.5 / 0.5–0.9 / > 0.9.
  - True sd abroad is √(sd² − 0.083).
  - The ranking within a tier is unknowable in 7 days.
  - Neither k-in-a-row nor a 30-min mean fixes the trigger problem.
  - Next: 3 more weekly pulls for EPWA, EFHK, EHAM, and no trading test.
  - Scripts in the session scratchpad (mispar_windy/), not kept.
- **Trader (execution):**
  - A brake, not a trigger: no YES on a bucket the station shows ≥ 1 °C past;
    skip or halve on disagreement days.
  - Caps: 1% per city-day, 2% per weather system, 4% per day, stop at −2%.
- **Challenger:** needs a test first. Conditions and the cheapest test are in
  `challenger/log.md` C-2026-12-17a.
