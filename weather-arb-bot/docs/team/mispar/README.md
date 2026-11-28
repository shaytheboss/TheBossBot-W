# Mr. Mispar (מר מספר) — statistics and probability

Agent definition: [`.claude/agents/mispar.md`](../../../../.claude/agents/mispar.md).
Numbers only: is it real or noise, what is it worth at the price we can actually
get, how much data do we need, how much to stake. Knows nothing about weather.

## Files

| File | What |
|---|---|
| `methods.md` | The team's evidence standard: what counts as a result, and how to report one |
| `stats_toolkit.py` | Standard-library statistics for binary contracts. `--selfcheck` verifies every function against textbook values |

## The toolkit at a glance

| Question | Function |
|---|---|
| Win rate and its 95% interval | `wilson_ci(k, n)`; small n: `clopper_pearson(k, n)` |
| Did k wins in n bets beat the price paid? | `beats_price(k, n, avg_price)` (exact one-sided) |
| Mean P&L when bets share a market/day | `clustered_mean(pnl, cluster_ids)`, `cluster_bootstrap_ci(...)` |
| Does it hold in both halves? | `time_split(pnl, times)` |
| How many bets to show an edge of e at price p? | `bets_needed_for_edge(p, e)`, `required_n(edge, sd)` |
| I sliced the data into 60 cells; is the best t real? | `expected_max_abs_t(60)` → ≈2.5 by chance alone |
| Value and stake | `ev_per_share`, `roi`, `break_even_rate`, `kelly_binary(q, price, fraction)`, `risk_of_ruin_mc` |
| Is a forecast calibrated? | `brier`, `log_loss`, `calibration_table` |
| Many tests at once | `holm(pvals)`, `benjamini_hochberg(pvals)` |

Two numbers to remember (both from the self-check):

- Proving a **+3¢ edge at a 75¢ price** takes about **1,180 independent bets**
  (one-sided, 80% power).
- Among **60 slices of pure noise**, the best one typically shows **|t| ≈ 2.5**.
