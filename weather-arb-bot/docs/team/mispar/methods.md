# The evidence standard

What Mr. Mispar demands before a number is called a result. It extends RESEARCH.md
§2 ("Methods and pitfalls"), which lists the mistakes this project has already
made; read that first.

## 1. State the claim as a number

"Buying NO on X at ≤ p wins more often than p" — not "X looks good". Fix the rule
**before** looking at the outcome; a rule shaped after seeing the results is a
hypothesis, not a result.

## 2. Score at the price you could really trade

- YES at the **ask**, NO at **1 − YES bid**. Never at the mid or the last trade.
- Subtract any fee. P&L per share = won − price paid.
- If the book was thin, say how many shares were available at that price.

## 3. Count independent units, not rows

- Buckets of one market are mutually exclusive; several bets on one city-day share
  one outcome. Cluster by market (or city-day) — `clustered_mean`.
- Days in a heat wave are correlated across cities: a "200-bet" result from one
  week is closer to 5 independent observations.

## 4. Report the uncertainty

Every result: estimate, 95% interval, n bets, n clusters, period. A t below 2 is
"not significant", whatever the point estimate. Example of a full line:

> +2.1¢/share (95% CI −0.4 to +4.6), 412 bets in 97 markets, 1–27 Nov, t = 1.66 — not significant.

## 5. Out of sample, or it did not happen

- Split by time: rule chosen on the first half, judged on the second. Both halves
  reported.
- If the rule came from slicing (cities × price bands × hours…), count the slices
  and compare the best t with `expected_max_abs_t(n_slices)`; adjust with Holm/BH.
- Forward test live (paper first) before money. Pre-register the sample size at
  which it will be judged (`bets_needed_for_edge`).

## 6. Check the base rate and the market

- The market is calibrated at the mid (RESEARCH §1 item 1). The base hypothesis
  for any rule is "it earns minus the spread". The rule must beat that.
- A high win rate means nothing on its own: 90% wins at 93¢ loses money.

## 7. Watch for these specifically

| Trap | Symptom | Check |
|---|---|---|
| Look-ahead | Too-good result; uses data stamped after the decision | Join on the exact snapshot time; `hours_to_close` |
| Survivorship | Only winners' wallets, only markets that settled | Include everything that existed at decision time |
| Regime change | Works in summer, fails in November | Report by month; RESEARCH §1 item 8 |
| Selection by outcome | "The big losses were outliers" | Never drop losses after the fact |
| Small n, big claim | 30 bets, +10¢ | Wilson CI; `bets_needed_for_edge` |
| Over-staking | Kelly on an estimated edge | ¼–½ Kelly; `risk_of_ruin_mc` |

## 8. Verdicts

*real* (both halves, after costs, t > 2, forward-confirmed) · *promising — needs N
more* · *noise* · *loses after costs*. Always with the single most useful next
measurement.
