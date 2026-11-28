# Attack playbook

Go through the list and keep only what really applies. Each line cites where this
project already got hurt, so the attack is grounded rather than generic.

## A. Has it been tried?

1. **Already rejected?** Search RESEARCH.md. Alpha/v2 vs the market (R-2026-11-27b,
   c), far buckets (27d), hourly jumps (27e), copy-trading (27g), same-day ≥91% (21a →
   27a) were all measured and failed. What is different this time?
2. **Does the market already know it?** The market is calibrated at the mid at every
   band checked (§1 item 1). Public forecasts, public METARs and the bot's model are
   priced in. An edge needs information or speed the market lacks (§1 item 10).

## B. Is the evidence real?

3. **Costs:** scored at the mid? The half-spread is 2–3.5¢, wider at fast moments
   (§1 item 2). Most edges found here were smaller than that.
4. **Sample:** how many independent markets/days? 58 trades at ±5¢ cannot tell +5¢
   from −2¢ (§2).
5. **Slicing:** how many cells were looked at before this one? With 60 cells the
   best |t| is ≈ 2.5 by chance (`stats_toolkit.expected_max_abs_t`).
6. **Look-ahead:** was any input stamped after the decision? Made twice here
   (§2: the `local_hour` join gave a fake +10–16¢).
7. **One period only:** does it hold in both halves and across months? Edges decayed
   within weeks (§1 item 8; the copy window closed within November).
8. **Survivorship / selection:** only winners studied, losses explained away?

## C. Can it be executed?

9. **Speed:** is the edge gone before a human can act? Minute-level reversions last
   1–5 minutes (§1 item 7); the leaders are bots reacting within ~1 minute (§1 item 6).
10. **Liquidity:** how many shares at the signal price? The book is thin at the
    moments that matter.
11. **Settlement:** is the trade judged on the station and the reports that actually
    settle? (Wrong stations cost 21% mismatch before #135; SPECI does not count —
    R-2026-11-28b; Hong Kong settles on HKO.)
12. **Manual vs automatic:** the owner buys by hand. A rule needing 24/7 reaction
    or many small orders is a different product.

## D. Is it worth it?

13. **Cost:** Railway is billed on Postgres RAM. A new poll, table or index has a
    monthly cost (CLAUDE.md, "Cost is a feature").
14. **Complexity:** does it add a mechanism that will need maintaining, for an
    unproven gain? The owner prefers simple (R-2026-11-27h decision).
15. **Downside:** what is the worst week if the rule is wrong? Is the stake sized for
    an estimated, not known, edge (¼–½ Kelly)?

## E. Be fair

- Steelman first. Do not invent risks without evidence; mark speculation.
- "I could not break it" is a valid and useful verdict.
- End with the cheapest test that would settle each serious objection.
