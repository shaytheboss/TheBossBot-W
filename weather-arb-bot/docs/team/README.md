# The team

The bot's research is run by a small team of specialist agents. The **manager** is
the main Claude session the owner talks to. It decides who to call, passes each
member the context it needs, combines the answers, records the results, and brings
the owner a recommendation. The members cannot talk to each other; everything goes
through the manager.

Agent definitions live in [`/.claude/agents/`](../../../.claude/agents/), and each
member's working files live in a folder here.

| Member | Hebrew | Role | Does not | Folder |
|---|---|---|---|---|
| **Adama** | אדמה | Geography and terrain: station settings, distances, elevation, sea/lake proximity, local wind regimes (sea breeze, foehn, marine layer, inversions) — *where* | probability, money, betting | [`adama/`](adama/README.md) |
| **Mr. Mispar** | מר מספר | Statistics and probability: real or noise, value at the tradable price, sample size, staking, calibration, multiple testing | weather | [`mispar/`](mispar/README.md) |
| **The Forecaster** | החזאי | Meteorology: models, run and release times, failure regimes, nowcasting, when the day's peak is in (Adama = *where*, the Forecaster = *when / what weather*) | prices, rules | [`forecaster/`](forecaster/README.md) |
| **The Trader** | הסוחר | Execution and risk: order book, spread, fees, maker vs taker, speed of repricing; exposure, correlated cities, stake size, loss limits | weather | [`trader/`](trader/README.md) |
| **The Referee** | השופט | Rules and settlement: source, station, rounding, which reports count, local day; whether the bot reads exactly that; data-source quality. Runs the rules check | probabilities, trading | [`referee/`](referee/README.md) |
| **The Challenger** | המאתגר | The opposite case: attacks a plan or result to refute it, realistically, and names the cheapest test that would settle it | soften conclusions | [`challenger/`](challenger/README.md) |
| **The Researcher** | החוקר | Every two days (scheduled): who makes money in the temperature markets and how; whether a copy window is open | trade | [`../research/reports/`](../research/reports/) |

**Post-mortems** of a trade are a procedure, not a member: the as-of timeline
tool and checklist in [`postmortem/`](postmortem/README.md), run by the manager
with whichever members step 1 leaves open.

## How the manager uses the team

- **A new idea or strategy:** RESEARCH.md first (has it been tried?) → data →
  **the Forecaster / Adama** if it depends on weather or place → **the Trader** —
  can it be traded, at what cost and risk → **Mr. Mispar** on the numbers →
  **the Challenger** before any build or change to a trading rule → a
  recommendation to the owner. Nothing is built without the owner's approval.
- **A result that looks too good:** Mr. Mispar and the Challenger, in parallel.
- **A rules, station or settlement question:** the Referee (Adama for the site).
- **A lost (or won) trade:** the post-mortem procedure.
- **Small questions** are answered by the manager directly. Calling an agent costs
  tokens, so the team is used when a specialist view changes the answer.

## Where results go

Members do not edit files; they return text. The manager records:

- research results → `docs/RESEARCH.md` (an entry per finding, null results included);
- station knowledge → `adama/terrain-notes.md` (mark what was measured);
- challenges and their outcomes → `challenger/log.md`.

## Adding a member

Write `.claude/agents/<name>.md` (frontmatter: `name`, `description` saying when to
call it, `tools`), make a folder here with a README, and add a row to the table.
