# Post-mortem — how the team investigates a trade

Not an agent: a procedure the manager runs, with a tool. A post-mortem asks one
question — **was it bad luck or a bad decision, given what was known at the
moment of entry?** — and ends with one lesson in RESEARCH.md.

## The tool

`asof_timeline.py` rebuilds what was known when the trade was entered and what
happened after — from public data, with no look-ahead (a METAR counts as known
five minutes after its observation time):

```bash
python -I weather-arb-bot/docs/team/postmortem/asof_timeline.py \
  --city chicago --date 2026-11-06 --bucket "48-49°F" --side YES \
  --entry "2026-11-06 21:45" --price 0.80 [--tz Asia/Jerusalem] \
  [--shadow <DATA>/shadow_in/shadow.csv]
```

It prints: the rule and station; the price at entry; the routine METARs
published by then and whether the bucket was already reached or dead; SPECIs
seen (which do not count); the bot's own view at the last hourly snapshot (with
`--shadow`); the settlement reading and when it was reached; the price path
after. METARs are available for about four weeks (aviationweather.gov).

## What to ask the owner for

City · market date · bucket · YES/NO · price paid · entry time (Israel) · amount
· why (a bot alert? which one — a screenshot) · when and how it was closed.
Ask for **two winning trades too**, as a control: studying only losses finds
"causes" in noise, and an 80¢ entry loses one time in five by design.

## Checklist (manager)

1. **Timeline** — run the tool. Note anything known at entry that contradicts the
   trade.
2. **Rules** (Referee) — was the trade judged on the right station, reports,
   rounding and day? Did a SPECI or a Wunderground reading drive it?
3. **Weather** (Forecaster, Adama) — what drove the outcome; could a competent
   forecaster have seen it at the entry time?
4. **Price and execution** (Trader) — what did the market say at entry; was the
   price fair, late, or the wrong side of a fast move; spread, fee, size.
5. **Numbers** (Mr. Mispar) — the probability the bet had at entry; is the loss
   within what that probability allows; is there a pattern across trades?
6. **The opposite case** (Challenger) — attack the conclusion before it becomes
   a rule.
7. **Verdict:** *bad luck* (a fair bet that lost) · *bad information* (something
   knowable was missed — which) · *bad rule* (the bot's or the owner's) · *bad
   execution* (price, timing, size). One lesson, one RESEARCH.md entry, and —
   only if it is a rule — a test that would have caught it.

Not every member is needed every time; the manager calls the ones whose
question is open after step 1.
