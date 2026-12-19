# Phase 4 tiny live Kalshi

Prove execution, not scale. This sprint builds the gates, dry-run intents,
fill comparison, kill-switch drill, and weekly risk report. It does not send
live orders.

## Why live size stays off

Phase 2 stayed in research: no sleeve beat the baselines after costs in both
quiet and shock regimes. Phase 3 scored the paper book and found weak
calibration. Those written results keep `research_allows_live` false.

Existing Kalshi gates also stay in force:

- dry-run by default
- `--mode live`, `--confirm-prod`, and `KALSHI_ALLOW_PROD_ORDERS=1`
- $1 per order, $3 open notional, 3 contract cap
- kill-switch blocks new exposure

The energy path never imports `margin.trading`. A live request is planned,
clipped, and refused.

## What runs

```bash
python cli.py energy-execute --offline --no-llm
python cli.py energy-execute --offline --no-llm --mode live --confirm-prod --send
python cli.py energy-kill-drill
python cli.py energy-risk-report --offline
python cli.py energy-phase4 --offline
python cli.py energy-phase4
```

`energy-execute` turns the routed briefing into Kalshi API-contract intents.
Paper research size is 10 barrels times the haircut. Live intents clip to the
$1 / $3 / 3-contract caps. On the offline 2026-12-17 fixture that is 350 paper
contracts clipped to 1 live contract at $0.89 notional.

The kill-switch drill simulates a trip. It does not write the live sentinel.
New exposure is refused. Flatten and cancel remain allowed to pass the halt
check; production still needs the env allow flag.

## Results

Live history, 237 aligned sessions, 2026-01-02 to 2026-12-15. These figures
are the first Phase 4 run. After the research fixes, paper equity on the same
tape is −154.42. See [`RESEARCH_FIXES.md`](RESEARCH_FIXES.md).

| Item | Value |
|---|---|
| Live orders | None |
| Research gate | Blocked |
| Paper fills matched to cost model | 169 / 169 |
| Live fills vs paper | Unavailable |
| Kill-switch drill | Passed |
| Friday flatten held | Yes |
| Paper equity | −46.24 |
| Fees | 9.02 |
| Implementation shortfall | 56.37 |
| Paper max drawdown | −262.13 |
| Week P&L, 2026-12-09 to 2026-12-15 | −17.23 |
| 2026-12-15 route | flat, no intents |

Paper fills match the Phase 2 cost model exactly: taker fee plus 5 bp
half-spread. That is a bookkeeping check. It is not live slippage.

On this machine the 2026-12-15 snapshot routed `flat`, so the session plan
had no intents. The offline fixture still shows the clip from research size
to the $1 cap.

## Exit gate

Halt behavior matched the model in the drill. Paper fills matched the cost
model. Live slippage cannot be scored because no live fills were sent.

The Phase 4 exit gate stays open. Live size is not justified. Phase 5 data
buying is a later decision; free data is not yet the binding constraint
compared with missing edge and weak calibration.
