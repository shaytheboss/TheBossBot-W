# Review of `34_` (R-2026-11-29i)

The checks Mr. Mispar, the Challenger and the manager ran on
`<DATA>/sensor_crossings.json` (written by `34_`) before the result was recorded:
clustering three ways, settlement scoring, entry-delay curve, stale-mid ages,
first-crossing-per-day, execution prices, the clock-shift test and the script-25
overlap. Kept as they were run on 29 Nov 2026: run each from `<DATA>` with the
repo checked out at `/home/user/TheBossBot-W` (some paths are absolute), e.g.

    cd <DATA> && python -I <repo>/weather-arb-bot/docs/research/scripts/34_review/manager_robustness.py
