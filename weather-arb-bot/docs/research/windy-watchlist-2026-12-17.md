# Windy stations to watch next to each settlement airport — 17.12.2026

**Not a buy signal.** In the US, nearby stations as accurate as the best ones
below made −0.3¢/share as a trigger (87 trades, R-2026-12-17b). Use them as a
**brake** only:
- never open a position on a station reading;
- don't buy YES on a bucket the station shows ≥ 1 °C past its top (after the
  offset below);
- skip or halve a city-day when the station has left its usual offset by
  > 1 °C (Trader).

How the list was made (R-2026-12-17c, script `research/scripts/53_`):
- Source: Windy Stations open-data API; the owner's key; history is 7 days
  (10–17.12).
- Candidates: all public stations ≤ 25 km from the 48 fields, 429 in all. 156
  are within 15 km, and only 48 of those sent data in the 7 days. In the
  15–25 km ring, 68 are online.
- Scoring: each station against the field's routine METAR at the same minute
  (± 5 min).
  - **offset** = the station's median minus the METAR, 10:00–17:00 local.
  - **day sd** = the scatter around that offset.
  - Abroad the METAR is whole °C (and so are 12 stations). The *true* sd is
    then about √(sd² − 0.08) (Mr. Mispar): 0.43 → 0.32, 0.48 → 0.38.
- Picks by **geography first** (Adama): open ground like the field, similar
  elevation and distance to water, not a roof, not a city core. The numbers
  were only a check.
- Tiers (Mr. Mispar): **A** day sd ≤ 0.5 · **B** 0.5–0.9 · **C** > 0.9. Seven
  days sort stations into tiers, not within a tier; the sd is known to ± ~22%.
- One December week: northern-hemisphere numbers are winter lows; summer will
  be worse (Forecaster).

## Fields with a usable station

| field | station (Windy id) | km | tier (day sd) | read it as | notes |
|---|---|---|---|---|---|
| Helsinki EFHK | Jupperinranta (f06840f5) | 13 WSW | A (0.39; ~0.26 true) | METAR − 0.1 | Every 10 min. Its agl was entered equal to its elevation (20): ask whether it is on a mast. Ahead of W/SW fronts; gets the sea breeze first in summer. Backups: Nuottaniementie (B 0.52, shoreline), Kaskisaari (B 0.54, island). |
| Amsterdam EHAM | Amsterdam Holendrecht (0GqjY2bF) | 12 E | A (0.43; ~0.32 true) | METAR − 0.2 | Polder like the field. Backups: Surfclub Ter Aar (f06434e0, A 0.45), Foodforest Broekermeer (A 0.45), Meteo Diemen (A 0.46, but agl 17). **The Amsterdam price already moves before the report (29% left), so there is little to get ahead of.** |
| Warsaw EPWA | DataLogger (73cc84f06e39b7) | 4 E | A (0.48; ~0.38 true) | METAR + 0.1 | Same plain, agl 2. Usually downwind (W flow). Backup: Oko Cyklonu (B 0.61). Warszawa Włochy (A 0.42) reads +1.0 °C and is likely by a house. The Warsaw price waits for the report (82%). |
| Seattle KSEA | Des Moines (yavs09Fp) | 7 S | B (0.58) | METAR + 0.3 | Same upland above the Sound; ahead of the SW marine push and fronts. Goblesweather (0.54) has implausible metadata (agl 23, dz +225); Alki Beach is on the water. |
| New York KLGA | Astoria Yacht Club (5IFK79UN) | 4 WSW | B (0.59) | METAR − 0.2 | Queens waterfront, **agl 18** (check); ahead in summer SW flow. Hempstead Harbour Club (B 0.55, 21 km) is a backup. CatHaus is a roof (agl 100): no. |
| Austin KAUS | 5000 block Pecan Springs Rd (uUfwunT) | 12 N | B (0.58 by day; 1.25 at night) | METAR − 0.4 | Same plain; ahead only of northers (Oct–Apr). |
| Dallas KDAL | scwdallas | 14 NNE | B (0.51) | METAR − 0.55 | **A roof (agl 25)** — a stopgap. No good ground-level station yet. |
| Chicago KORD | Wheaton pws (f06eb0d8) | 16 W | B (0.68) | METAR − 0.1 | Same till plain, agl 2; further from the lake, so warmer on lake-breeze days. Herrick Rd (0.41) has impossible metadata (dz +413). |
| Miami KMIA | Galloway Glen (f0601911) | 13 SSW | B (0.71) | METAR − 0.8 | Same flat plain; runs cool, maybe shade. The sea breeze caps KMIA first; Jun–Oct storms break the link. CGSC reads +4 °C, so it is broken. |
| Milan LIMC | IW2DZX-Solbiate Olona (f0043786) | 12 | B (0.79) | METAR ± 0 by day | Same high plain, home-built sensor (all-hours sd 1.9). The foothill stations are not usable. |
| Wellington NZWN | Petone Waterfront (wOECkr1W) | 13 | B (0.84) | METAR − 0.65 | Harbour shore; all the hill stations read 1.4–3.4 °C cool. The southerly change reaches the field first. |
| Tokyo RJTT | JQ1YUX (1f071498e) | 10 WNW | B (0.88) | METAR ± 0 | agl 12, ~8 km inland; upwind in the winter NW monsoon. The Tokyo price moves before the report (40% left). |
| Madrid LEMD | Rivas-Vaciamadrid Centro (f0647ea1) | 13 SSE | B (0.88) | METAR + 0.2 by day | Jarama valley like the field, but a town centre; its agl (625) is the elevation typed twice. The city stations read +1 to +5 °C. |
| Buenos Aires SAEZ | **wh2900, Monte Grande (lLcvmlMx)** | 7 E | B (0.89) | METAR − 0.5 by day | The owner's station. Same flat pampa, agl 2. By day it reads about 0.5 °C below the METAR, ± 0.9; at night it drifts more (all-hours sd 1.7). Ahead in NE flow, behind for the pampero. The price waits for the report (84%). |

## Weak or none — do not use

- **Cape Town FACT:** best 1.06; the stations are on slopes, behind Table
  Mountain, or on roofs.
- **San Francisco KSFO:** ≥ 1.12. They sit in the fog; read them only as a
  marine-layer gauge.
- **Los Angeles KLAX:** GW7960 sits inland of the marine layer, +1.9 °C by day,
  sd 1.17.
- **Tel Aviv LLBG:** LamedBurla (0.86) is seaward and on a 29 m mast. It gets
  the sea breeze 1–2 h before LLBG: a timing hint, not a temperature.
- **Taipei RCSS, Manila RPLL, Singapore WSSS, Denver KDEN, Paris LFPB:**
  urban, rooftop, or 20+ km away; all sds > 1.
- **London EGLC:** the near stations are offline; the 15–25 km ones are on
  slopes, sd 0.67–1.03.
- **Atlanta KATL:** the only one is on a 118 m tower.
- **Mirrors of the airport itself — exclude by name, not by score:**
  - "KLAX - Los Angeles Intl", "Miami International Airport", "Wellington
    Airport", "Denver International Airport";
  - all offline this week;
  - if they return they copy the METAR: a perfect score with nothing new.
- **No public Windy station within 25 km:** Jeddah, Busan, São Paulo, Moscow,
  Lucknow, Guangzhou, Wuhan, Shanghai, Qingdao, Chongqing and Chengdu.
  Elsewhere every candidate was offline or > 20 km away: Toronto, Munich,
  Ankara, Istanbul, Mexico City, Panama, Karachi, Seoul, Kuala Lumpur, Beijing
  and Shenzhen.
  - What to look for is in Adama's notes (R-2026-12-17c), e.g. Ankara: steppe
    at 900–1,000 m; Munich: Erdinger Moos, 430–460 m.

## Before relying on any of this

1. Pull again weekly for ~4 weeks (Windy keeps 7 days). Keep a station only
   if it passes again with the offset fixed from the earlier weeks (Mr.
   Mispar, Challenger). That needs the key in the environment's network
   secrets, so that a scheduled run can use it.
2. The cheapest useful test (Challenger): the owner's Real track buys at these
   fields over the same 7 days, against what the station showed ~9 min before
   each buy. Did the station contradict any? Did those buys do worse? Kill
   rule: < 5% contradicted, or no difference.
