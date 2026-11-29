# The Trader (הסוחר) — execution and risk

Agent definition: [`.claude/agents/trader.md`](../../../../.claude/agents/trader.md).
Can it be traded, at what cost, how fast, how much — and inside which limits.

## Market facts, measured (with sources)

| Fact | Number | Source |
|---|---|---|
| The market is calibrated at the mid | a bucket at X¢ wins ≈ X% at every band checked | RESEARCH §1 item 1 |
| Typical half-spread | ~2¢ at 15–70¢, ~3.5¢ at 70–85¢ | §1 item 2 |
| Half-spread at signal moments | ~7¢ median, often 20–50¢ | §4 |
| A dead bucket (routine max past its top) | 5.6¢ ten minutes before the report → **0.30¢** when it is public → 0.09¢ five minutes later | R-2026-11-29a |
| A 20¢+ drop in 15 minutes | recovers within 1–5 minutes (+2.1¢ after half-spread at 1 min, ~0 at 5) | §1 item 7 |
| The most profitable wallet | a bot buying ~1 minute after each ECMWF release, mostly one day ahead | R-2026-11-27g |
| Copying the leaders an hour later | ~0 in the second half of November | R-2026-11-27g |
| Intraday buys below a 70¢ ask | lost in both halves (−6.35pp, −5.27pp) | §1 item 11 |
| Tick / minimum order | 1¢ / 5 shares (Gamma `orderPriceMinTickSize`, `orderMinSize`) | checked 29.11.2026 |
| **Fees** | **every** temperature market (1,540 checked 29.11) has `feesEnabled: true`, `feeType: weather_fees`, `feeSchedule {rate: 0.01, exponent: 1, takerOnly: true, rebateRate: 0.25}` — also the closed 6.11 markets | Gamma, 29.11.2026 |

## Open questions you own

1. **The fee in cents per share.** The schedule above is what Gamma shows; the
   formula that turns it into a charge was not verified (the docs site is not
   reachable from these sessions). Measure it from real fills (the owner's trade
   history, or the data API's trades) before quoting a number. None of the
   research so far subtracted fees, and the bot has no notion of them — every
   "after the half-spread" result is slightly optimistic until this is known.
2. **Maker vs taker.** "Limit orders suffer adverse selection" is in the history
   with no numbers. With a 25% maker rebate, quantify fill rate and what
   happens to the price after a fill.
3. **Risk limits** (not adopted — for the owner to decide): exposure per city-day,
   per weather system (cities that move together — the bot's intraday "clusters"
   are one grouping), per day; a daily loss cap; stake as a fraction of bankroll
   (Mr. Mispar: ¼–½ Kelly on an estimated edge).

## How the owner trades

By hand, after an alert or a look at the dashboard: minutes, not seconds. A rule
that needs a reaction inside a minute, or many small orders, is a different
product (playbook item 12).
