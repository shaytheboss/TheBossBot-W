# Aircraft temperatures near the airport — the Forecaster's review (16.12.2026)

Written before any data was compared; the test and its result are in
RESEARCH.md R-2026-12-16a. Recorded by the main session (members do not edit
files). Figures marked *calc* are the Forecaster's arithmetic, not measurements.

**What aircraft report**
- **AMDAR/ACARS:**
  - A heated TAT probe on the forward fuselage; static temperature
    SAT = TAT/(1 + 0.194 M²), sent in 0.1 K steps.
  - ARINC 620 reporting: every 6 s from the take-off roll to 90 s after
    lift-off, every 20 s to top of climb, every 60 s on approach.
  - Warm bias about +0.5 K against radiosondes, by type and flight phase.
    TAMDAR is rated ±1 °C.
  - Reports on the ground are flagged, because the probe heater's error can
    reach 8 °C at low airspeed.
- **Mode-S EHS:**
  - BDS 4,4 (MRAR) carries a real temperature in 0.25 °C steps, but under 5%
    of aircraft answer, and it is apparently not requested in the US.
  - Temperature derived from Mach and TAS (BDS 5,0/6,0), from rounding error
    alone: ~4 K per report at Mach 0.21 / 140 kt (*calc*). Mirza et al. find
    2.5 K near the surface.
- **ADS-B:** carries no temperature at all.

**The owner's bias questions**
- **Engine heat:** none in flight; the probe sits ahead of the engines. On the
  ground, jet wash, the APU and hot pavement do heat it.
- **Ram heating at approach:** ≈ 2.5 K, corrected to ±0.1 K (*calc*).
- **2 m minus aloft, sunny midday (*calc*, surface-layer theory):**

  | height | 30 m | 100 m | 300 m |
  |---|---|---|---|
  | 2 m warmer by | 1.3–2.5 K | 2.2–3.6 K | 4.3–5.7 K |

  This varies by at least ±0.6 K from day to day. A marine layer or sea breeze
  (LAX, SFO) can flip the sign.
- **Timing:** the ground heats first, so the air aloft lags the 2 m peak.

**Verdict:** ±0.5 °C live before the METAR — no. There is no legal live US
source, the surface-layer offset varies, and the air aloft cannot lead the
sensor. It may be useful for the trend, but that is slower than the sensor
itself. The cheapest test is the public 48-hour MADIS data against IEM's
one-minute ASOS; the Forecaster expected 1–2 K scatter. (Measured: sd 1.27 °C
after offsets — R-2026-12-16a.)

Sources:
- [de Haan 2022](https://amt.copernicus.org/articles/15/811/2022/)
- [amt-2020-519](https://amt.copernicus.org/preprints/amt-2020-519/amt-2020-519.pdf)
- [SKYbrary AMDAR](https://skybrary.aero/articles/aircraft-meteorological-data-relay-amdar)
- [WMO AAA spec](https://old.wmo.int/extranet/pages/prog/www/OSY/Meetings/AMDAR-Panel-14/documents/INF.4.3.2_AAA_v3_Spec_D2.pdf)
- [Ballish & Kumar](https://ruc.noaa.gov/amdar/docs/bams_ballish_kumar.pdf)
- [NASA TAMDAR](https://ntrs.nasa.gov/api/citations/20050051574/downloads/20050051574.pdf)
- [MADIS restrictions](https://madis.ncep.noaa.gov/acars_restrictions.shtml)
- [EMADDC 2025](https://amt.copernicus.org/articles/18/3341/2025/)
- [Mirza et al.](https://centaur.reading.ac.uk/65960/1/MirzaEtAl_AuthorFinalVersion.pdf)
- [Drüe 2010](https://link.springer.com/article/10.1007/s10546-010-9485-0)
- [readsb README-json](https://github.com/wiedehopf/readsb/blob/dev/README-json.md)
