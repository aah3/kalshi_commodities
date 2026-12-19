# Phase 3 paper routed book

Research only. Paper fills stay inside this process. No live orders.

## What runs

Each session:

1. Build a snapshot
2. Detect regime
3. Write an oil-expert assessment
4. Route a sleeve, horizon, and size haircut
5. Store the briefing
6. Apply the route to the paper book
7. Score the assessment against the next 1 and 5 Brent sessions
8. Log a review when the call was wrong

```bash
python cli.py energy-brief --offline --no-llm --store
python cli.py energy-paper --offline --no-llm
python cli.py energy-paper-replay --offline
python cli.py energy-paper-replay
python cli.py energy-review
python cli.py energy-review --date 2026-03-02 --notes "bullish call missed the fade"
```

Runtime files live under `data/energy/briefings`, `data/energy/paper`, and
`data/energy/reviews`. They stay out of git.

## Replay setup

The historical replay uses aligned FRED Brent and WTI from 2026-01-02 to
2026-12-15, plus EIA weekly stocks when available. Headlines are missing on
the historical tape, so shock days come from a $3 Brent move. The rules
assessor is used. Size is 10 barrels times the router haircut. Friday flatten
is on. Paper fills pay the Phase 2 cost model: taker fee plus 5 bp half-spread.
Implementation shortfall is the half-spread versus the decision mid.

## Replay results

Live history replay, 237 aligned sessions:

| Item | Value |
|---|---|
| Process stable | Yes |
| Assessment scored | Yes, 232 five-session scores |
| Live orders | None |
| Paper equity | −46.24 |
| Fees | 9.02 |
| Implementation shortfall | 56.37 |
| Fills | 169 |
| 1-session hit rate | 48.3% |
| 5-session hit rate | 31.5% |
| Directional 5-session hit rate | 42.4% on 118 bullish calls |
| Bearish calls | 0 |
| Auto reviews | 162 |

Sleeve counts on the live replay: slow momentum 98, flat 62, Brent–WTI 44,
inventory surprise 33.

The rules expert never issued a bearish call on this tape. Neutral calls were
marked wrong whenever the next five sessions moved 2% or more, which happened
often in 2026. Directional accuracy was below a coin flip.

A later bug fix stopped treating crash days as bullish and let inventory
surprise trade. Re-scored numbers are in [`RESEARCH_FIXES.md`](RESEARCH_FIXES.md).
Calibration is still weak.

The expert and quiet-week rebuild is in
[`EXPERT_QUIET_REBUILD.md`](EXPERT_QUIET_REBUILD.md). After that rebuild the
paper book is flatter and lost less on this tape. Calibration is still weak.

## Exit gate

The paper process is stable and assessments are scored. No live orders were
sent.

Calibration is weak. Combined with the Phase 2 result, the book stays in
research. Phase 4 live size is not justified by this paper run.

## Human review

Auto reviews record the date, bias, sleeve, 1-day and 5-day Brent returns, and
why the call missed. A person can append notes with `energy-review --date
--notes`. The review log is the place to write why the expert was wrong, not
a prompt to loosen risk.
