# Phase 2 costed strategy research

Research only. This note does not recommend a live order.

## Question

After costs, Friday flatten, and weekend gaps, does any Phase 2 sleeve beat
flat and buy-and-hold in more than one regime?

## Setup

| Item | Choice |
|---|---|
| Prices | FRED `DCOILBRENTEU` and `DCOILWTICO`, aligned dates, 2026-01-02 to 2026-12-15 |
| Size | 10 barrels |
| Fees | Kalshi Energy SCM tier-0 taker 0.0080% of notional |
| Spread | 5 bp half-spread on every trade |
| Friday flatten | On for every sleeve and for the flattened long baseline |
| Weekend gaps | Measured on unflattened buy-and-hold |
| Shock day | Absolute Brent change of at least $3 |
| Shock rule | Momentum needs two confirming sessions and uses a 0.35 size haircut |
| Spread halt | Flatten and wait 3 sessions after a $3 spread jump, or a $2 jump on a shock day |
| Funding gate | Enter only when expected payment exceeds 2× round-trip cost |
| Walk-forward | Causal daily signals, scored by month and by quiet vs shock |

Reproduce with:

```bash
python cli.py energy-backtest --offline
python cli.py energy-backtest
```

`--offline` uses `tests/fixtures/energy/phase2_daily.json` plus the hourly and
funding fixtures. Live mode reads local FRED history and any recorded Kalshi
Brent funding.

## Baselines

| Book | Net P&L | Quiet | Shock | Max drawdown | Notes |
|---|---|---|---|---|---|
| Flat | 0.00 | 0.00 | 0.00 | 0.00 | No trades |
| Buy-and-hold | 213.14 | 42.04 | 171.10 | 696.80 | Holds weekends. Worst gap −146.30 on 20–23 Mar |
| Buy-and-hold, Friday flatten | 398.33 | 6.41 | 391.92 | 796.18 | Pays 55.57 in costs; avoids most weekend gaps |

Unflattened buy-and-hold recorded 50 weekend gaps. The worst was the
20–23 March 2026 gap, −146.30 on 10 barrels.

## Sleeves

| Sleeve | Net P&L | Quiet | Shock | Trades | Costs | Result |
|---|---|---|---|---|---|---|
| Slow momentum | 175.27 | −77.22 | 252.48 | 111 | 50.79 | Beat flat. Lost money in quiet weeks. Did not beat flattened buy-and-hold |
| Brent–WTI spread | 40.52 | 40.52 | 0.00 | 4 | 3.68 | Small quiet-regime gain. Halted through shock. Did not beat either long baseline |
| Hourly momentum | n/a on live FRED | | | | | Daily history cannot score it. Offline hourly fixture is a plumbing test only |
| Curve carry | 0.00 | 0.00 | 0.00 | 0 | 0.00 | No free curve-slope series ingested |
| Funding carry | 0.00 | 0.00 | 0.00 | 0 | 0.00 | 30 recorded Brent funding prints; max abs rate 0.00092. None cleared 2× round-trip cost |

Slow momentum month P&L after costs:

| Month | Slow momentum | Flattened buy-and-hold |
|---|---|---|
| 2026-01 | 0.00 | 83.99 |
| 2026-02 | −32.40 | 35.72 |
| 2026-03 | 254.87 | 667.06 |
| 2026-04 | −120.62 | −246.03 |
| 2026-05 | −117.98 | −294.26 |
| 2026-06 | 175.14 | −227.33 |
| 2026-07 | 194.91 | 242.52 |
| 2026-08 | −81.18 | −8.95 |
| 2026-09 | 8.27 | 117.81 |
| 2026-10 | −131.06 | 143.51 |
| 2026-11 | 84.32 | 26.47 |
| 2026-12 | −59.01 | −142.19 |

Momentum beat the flattened long book in April, May, June, November, and
December. It lagged badly in March, when simply being long Brent captured the
war grind.

## Exit gate

**Stay in research.** No sleeve beat flat and Friday-flattened buy-and-hold
after costs in both quiet and shock regimes.

Slow momentum is the least-bad directional sleeve: positive full-sample P&L,
smaller drawdown than buy-and-hold, and no weekend gaps. Quiet-week losses
and March beta mean it is not yet an edge.

The Brent–WTI sleeve made a small costed profit and stayed flat in shock, which
is the halt working. Four trades are not enough evidence.

Funding harvest correctly stayed flat: recorded payments did not clear the
cost multiple.

Curve carry stays unimplemented until a free slope series exists. EIA NYMEX
contract hist pages stop after 5 April 2024, so that official free curve
cannot score 2026. See [`RESEARCH_FIXES.md`](RESEARCH_FIXES.md).

## What this means for Phase 3

Paper trading can still run the router, but Phase 3 should treat every sleeve
as unproven. Do not promote a sleeve to live size from this study.

A later quiet-week rebuild is in [`EXPERT_QUIET_REBUILD.md`](EXPERT_QUIET_REBUILD.md).
Removing March quiet-day beta left slow momentum negative on this tape.
