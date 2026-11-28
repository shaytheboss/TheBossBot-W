# Terrain notes — per settlement station

**General knowledge, not measured.** These notes describe each station's setting
and the local effects that typically push its daily high away from a regional
forecast. They come from geographic and climatological knowledge, not from this
project's data, and they have not been checked against METARs. Treat them as
hypotheses: before a note drives a decision, measure it. Measured facts
(position, elevation, distance to the sea, neighbours) are in
[`stations.md`](stations.md).

When a note is confirmed or contradicted by data, change it here and point to the
RESEARCH.md entry. Format: setting · what moves the daily high · caution.

## Measured: how stations send SPECI reports (November 2026, R-2026-11-28d)

SPECI reports do not count for settlement. Per station (SPECI / all reports):
UUWW 447/1781, MMMX 226/893, KSEA 130, KSFO 125, KMIA 110, KATL 109, KHOU 85/749,
FACT 68/729; the half-hourly European, Chinese and other stations sent none in
the aviationweather.gov feed. MMMX and FACT SPECIs often follow a ~2°C jump
(MMMX: +2/+3°C in 59, −2°C in 48), so they cross buckets in the morning warm-up
and the next routine catches up. US SPECIs follow weather: cloud breaking, gusts,
showers, fronts. That is where a SPECI can set a higher max than any routine
report. A SPECI without a T-group carries whole °C only, which can round up past
a bucket edge (Atlanta 4.11).

---

## Europe and the Middle East

- **Amsterdam EHAM** — Flat reclaimed polder about 2 m below sea level, ~10 km from
  the North Sea, open grassland, little urban heat. Onshore W–NW wind and sea breeze
  hold spring and summer highs down; E wind from the continent brings the warm days.
  Three of its five neighbours (EHQS/EHQW/EHQN) are offshore helipads, which follow
  the sea temperature rather than the land.
- **Ankara LTAC** — Esenboğa, ~950 m on the Central Anatolian plateau, ~25 km NE of
  the city, ~180 km from the Black Sea. Dry and continental, with a large
  day–night range. Winter inversions and fog in the basin can cap highs for days.
- **Helsinki EFHK** — Vantaa, ~13 km inland from the Gulf of Finland, flat forest
  and fields. Sea breeze cools the coast in spring and early summer, less so at
  Vantaa. In winter, low cloud and snow cover keep the day–night range small.
- **Istanbul LTFM** — The new airport, on the Black Sea coast NW of the city, ~100 m,
  surrounded by forest, ~7 km from the sea. NE "poyraz" winds off the Black Sea
  keep it cool; SW "lodos" winds bring warm spells. LTBA (Atatürk), on the Sea of
  Marmara side, runs a different regime.
- **London EGLC** — London City Airport in the Royal Docks, E London: dense urban
  area beside the Thames and open dock water. Strong urban heat island, especially
  at night. **The bot's seed and its neighbour table use EGLL (Heathrow, W London)**
  — a different site whose highs can differ by around a degree on some days.
- **Madrid LEMD** — Barajas, ~600 m on the central Meseta plateau, NE of the city,
  ~300 km from the sea; the Sierra de Guadarrama lies to the NW. Dry and continental,
  with a big day–night range. Summer highs are among the most forecastable; winter
  inversions can hold highs below forecast.
- **Milan LIMC** — Malpensa, ~220 m, NW of Milan on the upper Po plain by the Ticino,
  in the Alpine foothills. Po valley fog and inversions in autumn and winter can
  keep highs far below forecast. North foehn off the Alps brings sudden warm,
  dry days. LIML (Linate, in the city, lower) runs warmer.
- **Moscow UUWW** — Vnukovo, ~200 m, SW of the city on the East European plain,
  among forest. Continental; snow cover and low stratus dominate late autumn and
  winter, and highs then depend mainly on cloud.
- **Munich EDDM** — On the Erdinger Moos, ~450 m, NE of the city, on the Bavarian
  plain north of the Alps. South foehn brings warm spikes of several degrees
  that models can miss. Autumn and winter fog and inversions over the moor cap highs.
- **Paris LFPB** — Le Bourget, N of Paris, in the urban fringe of the flat Seine
  basin, ~145 km from the Channel. A moderate urban heat island; the regime is
  close to LFPG (CDG, 9.5 km NE, more rural).
- **Tel Aviv LLBG** — Ben Gurion, on the coastal plain ~14 km from the
  Mediterranean. The afternoon sea breeze caps highs. Easterly desert winds
  (sharav/hamsin, mostly spring and autumn) give the big upside misses: sudden
  heat when the sea breeze fails.
- **Warsaw EPWA** — Chopin, ~110 m on the flat Masovian plain, ~250 km from the
  Baltic. Continental with few local effects; highs follow air mass and cloud.
- **Jeddah OEJN** — On the Red Sea coastal plain, ~7 km from the sea, with the Hejaz
  mountains to the east. Hot and humid; the afternoon sea breeze limits highs.
  Easterly offshore winds from the interior bring the extreme-heat days.

## Asia

- **Beijing ZBAA** — Capital Airport, NE of the city on the North China Plain, ~30 m;
  mountains to the N and W, Bohai Sea ~150 km SE. NW downslope winds bring dry,
  clear warm days; in winter, stagnant inversions and smog can hold highs below
  forecast. Spring dust.
- **Busan RKPK** — Gimhae, in the Nakdong River delta, ~2 km from the sea, with hills
  around. Strong sea-breeze and monsoon influence; typhoons in late summer.
- **Chengdu ZUUU** — Shuangliu, SW of the city, ~500 m on the floor of the Sichuan
  Basin, with the Tibetan Plateau to the W. One of the cloudiest places in China,
  with weak winds and persistent overcast. Cloud cover is the main driver of the high.
- **Chongqing ZUCK** — Jiangbei, ~400 m in hilly terrain near the Yangtze–Jialing
  confluence, eastern Sichuan Basin. A summer "furnace": humid, little wind. Winter
  fog and low cloud.
- **Guangzhou ZGGG** — Baiyun, N of the city, Pearl River Delta, ~45 km from open
  water. Humid subtropical, with monsoon rain and occasional typhoons. Convection
  and cloud cap summer highs.
- **Hong Kong — HKO HQ** (settlement) — The Observatory in Tsim Sha Tsui, Kowloon:
  dense urban, ~30 m, harbour ~1 km. Settles on HKO's "Absolute Daily Max".
  **The bot reads VHHH**, on the reclaimed island of Chek Lap Kok, 26 km W,
  surrounded by sea and more wind-exposed: a different microclimate (15% bucket
  match, RESEARCH §1 item 9).
- **Karachi OPKC** — Jinnah, ~13 km from the Arabian Sea. The SW sea breeze caps
  highs for most of the year. When northerly winds from the interior shut off the
  sea breeze (pre-monsoon, and autumn), highs jump. Those are the big misses.
- **Kuala Lumpur WMKK** — KLIA at Sepang, ~16 km from the Strait of Malacca,
  lowland. Equatorial with little seasonal change; afternoon convection decides
  the high. WMSA (Subang) is nearer the city.
- **Lucknow VILK** — ~120 m on the flat Indo-Gangetic plain. Pre-monsoon heat with
  hot "loo" winds (May–June). Dense winter fog (Dec–Jan) can hold highs far
  below forecast, a classic forecast miss.
- **Manila RPLL** — NAIA, ~3 km from Manila Bay. Tropical monsoon climate with sea
  breeze; rain and cloud in the wet season (Jun–Oct), typhoons.
- **Qingdao ZSQD** — Jiaodong airport (opened 2021) on the north side of Jiaozhou
  Bay, ~20 km from the open Yellow Sea. Maritime; spring and early-summer sea fog
  can cap highs well below inland values.
- **Seoul RKSI** — Incheon, on reclaimed land on Yeongjong Island, surrounded by
  sea. Maritime: cooler than central Seoul in spring and summer, sometimes by
  several degrees, with sea fog. RKSS (Gimpo, 32 km E, toward the city) runs warmer.
  The station audit recorded a loss where "Seoul read 31°C and the 26°C bucket
  won", consistent with reading the wrong site.
- **Shanghai ZSPD** — Pudong, on the East China Sea coast. Maritime; often 1–2°C
  cooler than ZSSS (Hongqiao, urban, 42 km W) on summer days. Plum rains in June,
  typhoons in late summer.
- **Shenzhen ZGSZ** — Bao'an, on reclaimed land on the E shore of the Pearl River
  estuary. Maritime subtropical.
- **Singapore WSSS** — Changi, at the island's E tip on the coast. Equatorial, with
  a small range of daily highs; showers and storms decide the high.
- **Taipei RCSS** — Songshan, inside the Taipei Basin, urban, surrounded by mountains.
  The basin traps heat: summer highs often exceed the coast's (RCTP, Taoyuan,
  32 km W, near the sea). Afternoon thunderstorms; occasional foehn-like warm winds.
- **Tokyo RJTT** — Haneda, on reclaimed land on Tokyo Bay. The sea breeze caps summer
  highs relative to inland stations (RJTY Yokota, 45 km WNW, ~130 m higher, is
  typically hotter on summer afternoons).
- **Wuhan ZHHH** — Tianhe, N of the city on the Jianghan plain, among lakes and the
  Yangtze. A humid summer "furnace"; winter overcast.

## Americas

- **Atlanta KATL** — Hartsfield-Jackson, ~310 m on the rolling Piedmont, S of downtown,
  ~370 km from the coast. **Cold-air damming** ("the wedge"): cool, cloudy NE flow
  trapped east of the Appalachians, mostly Oct–Apr, can hold highs far below model
  forecasts. Humid summers.
- **Austin KAUS** — Bergstrom, ~150 m, E of the city on the Blackland prairie, below
  the Balcones Escarpment. KATT (Camp Mabry) is higher, more urban and to the W.
  Gulf moisture vs dry westerly air (the dryline) drives large day-to-day swings in spring.
- **Buenos Aires SAEZ** — Ezeiza, on the flat Pampas, SW of the city, ~27 km from the
  Río de la Plata estuary (the land mask counts the estuary as sea). Less urban
  than SABE (Aeroparque, on the waterfront). Hot northerly winds bring warm spells,
  and a "pampero" (SW cold front) brings sharp drops.
- **Chicago KORD** — O'Hare, ~200 m, ~23 km W of Lake Michigan. The land mask counts
  the lake as land, so "open sea > 400 km" understates the water effect. The lake
  breeze cools the shore in spring and early summer; O'Hare is far enough inland
  to stay warmer than KMDW and the lakefront on those days.
- **Dallas KDAL** — Love Field, inside the city, ~150 m, on the N Texas prairie. Urban
  heat island; KDFW (18 km W) is more open. Fronts and the dryline produce sharp swings.
- **Denver KDEN** — Denver International, ~1,650 m on the open high plains ~30 km NE
  of downtown, E of the Front Range. Chinook (warm downslope westerlies) brings
  warm spikes in the cool season. Upslope easterly flow brings cold, cloudy days
  that models can underplay. **The bot's neighbour table is keyed on KBKF**
  (Buckley, Aurora) — not the settlement station in the November rules.
- **Houston KHOU** — Hobby, SE Houston on the flat coastal plain, ~27 km from Galveston
  Bay. Gulf sea breeze; humid; the urban heat island affects it.
- **Los Angeles KLAX** — ~5 km from Santa Monica Bay. The marine layer ("May Gray /
  June Gloom") caps highs. **Santa Ana** offshore winds (Oct–Mar) produce the big
  warm misses. Inland stations behind the hills are much hotter on marine-layer days.
- **Mexico City MMMX** — Benito Juárez, ~2,230 m on the floor of the Valley of Mexico
  (an old lake bed), ringed by mountains. Altitude keeps highs moderate. The dry
  season (Nov–Apr) brings sunshine and a big day–night range; in the wet season,
  afternoon storms cap highs. MMCB (Cuernavaca) sits ~940 m lower and is not
  comparable.
- **Miami KMIA** — ~11 km from Biscayne Bay, flat. Sea breeze and wet-season afternoon
  storms; day-to-day variation in summer highs is small.
- **New York KLGA** — LaGuardia, on Flushing Bay and the East River, water on two sides.
  The bay and sea breeze can cool it in spring; the urban surroundings warm it.
  KNYC (Central Park, 7.5 km W, in a park) and KJFK (on Jamaica Bay, often cooler
  in sea-breeze season) behave differently.
- **Panama City MPMG** — Albrook "Marcos A. Gelabert", near the Pacific entrance of the
  Canal. Tropical; the wet (May–Dec) vs dry season sets the cloud and the high.
- **San Francisco KSFO** — On the W shore of San Francisco Bay. Marine air pushes
  through the San Bruno Gap and fog caps summer highs. Offshore-wind days
  (autumn) bring sudden heat. Very sensitive to marine-layer depth.
- **São Paulo SBGR** — Guarulhos, ~750 m on the Planalto, NE of the city. The ocean
  is ~58 km away but behind the Serra do Mar escarpment. SBST (Santos, on the coast,
  ~740 m lower) is not comparable. Cold fronts from the south; summer convection.
- **Seattle KSEA** — Sea-Tac, ~130 m on a ridge between Puget Sound and the Green
  River valley. Marine climate; summer offshore flow brings heat spikes. KBFI and
  KRNT sit in the valley ~110 m lower (their Oct–Nov lift is strongly negative in
  stations.md: they behave differently from the ridge in the cool season).
- **Toronto CYYZ** — Pearson, ~170 m, ~20 km N of Lake Ontario (the land mask counts
  the lake as land). The lake breeze cools CYTZ (the island airport) and downtown in
  spring and summer; Pearson stays warmer.

## Oceania and Africa

- **Wellington NZWN** — Rongotai isthmus between Lyall Bay (Cook Strait) and the
  harbour. Very windy (the Cook Strait wind tunnel) and maritime, with a small
  day–night range. NW foehn days are the warm ones.
- **Cape Town FACT** — ~50 m on the sandy Cape Flats between Table Mountain and the
  Hottentots-Holland range; False Bay ~13 km S, the cold Benguela-fed Atlantic to the W.
  The summer SE "Cape Doctor" keeps it moderate. **Berg winds** (hot offshore NE–E
  downslope winds, mostly autumn and winter) bring sudden heat, a known
  forecast miss.
