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
