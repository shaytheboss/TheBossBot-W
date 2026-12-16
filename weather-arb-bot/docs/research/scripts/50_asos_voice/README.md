# The ASOS voice reading — whole °C, every minute (R-2026-12-16b)

Every US ASOS speaks its current observation by telephone (and at some fields
on VHF), updated each minute, with the temperature in **whole °C**. These
scripts rewrite IEM's one-minute files (`<DATA>/asos1min/*.csv`) as what that
voice reading would *prove*. `34_` and `48_ report` then run on them unchanged.
Run them as they were run on 16 Dec 2026; some paths are absolute.

- `voice_transform.py IN OUT` — the manager's first pass. It rounds the
  one-minute value, so it **fires about 2 min early** and on noisier values.
  **Superseded** by `voice5.py`.
- `voice5.py IN OUT exact|orig|f5` — the Challenger's faithful version:
  - the reported temperature is the rounded mean of the last 5 one-minute
    values (at least 4 present);
  - that is converted to whole °C, and the reading is written as the smallest
    whole °F consistent with it (`exact`).
- `lagmatch.py` — the evidence for the 5-minute mean: it matches the routine
  METAR's °F in 99.9% of 6,440 November reports, against 90.5% for the best
  single minute.
- `path2.py` — the YES mid around each faithful crossing. It is flat to
  +2 min and falls 3–6¢ by +5.
- `bylag.py` — the edge by entry delay, at 3¢ over the mid.

Each data folder needs `metar_rcpt/` and `ph/` (symlinks are fine) plus the
rewritten `asos1min/`; then run
`python -I ../34_one_minute_sensor_vs_market.py <DIR>` and
`python -I ../48_sensor_gap_out_of_sample.py report <DIR>`.
