# Research fixes on free data

Research only. No live orders. Paid freight, flows, and official ICE curve
were not purchased.

## Bugs found after Phase 4

1. Crash days were often scored bullish. A Brent drop of $3 or more set
   `shock`. If Brent–WTI was still wide, the rules expert treated that as
   `shock and tight` and went long. On 2026-04-08 Brent fell $16.10 and the
   expert was bullish.
2. The bearish branch was unreachable on those crash days, because the shock
   branch ran first. The Phase 3 replay therefore printed zero bearish calls.
3. The paper book ignored `inventory_surprise`. The router could select that
   sleeve, then the book stayed flat because the expert bias was neutral.
4. Regime prices fell back to Kalshi API-contract quotes near $0.89 without
   converting to dollars per barrel. Brent–WTI tightness could disappear if
   FRED was missing.
5. EIA hist inventory fallback did not compute week-on-week change, so
   tightness from stocks could be missing on a live snapshot.
6. EIA weekly crude exports `WCREXUS2` were listed as a free physical-flow
   proxy and were not ingested.

## Free curve check

EIA NYMEX contract 1 and 2 hist pages still exist. The page itself says
futures prices after 5 April 2024 are not available. That free official curve
cannot score 2026 carry. Curve carry stays flat. Yahoo or paid ICE/CME
settlements remain later options. This is a data gap, not a reason to buy
until a sleeve is otherwise ready.

## What changed

- Down shock plus tightness: neutral and flat
- Down shock without tightness: bearish fade
- Up shock plus tightness: unchanged bullish path
- Paper `inventory_surprise`: long a large draw, short a large build
- Contract quotes below $5 convert to barrel prices
- Snapshot hist stocks now carry week-on-week change
- Ingest and snapshot can attach EIA `WCREXUS2` exports when no freight CSV
  is present

## Re-scored live history

Same 237 aligned sessions, 2026-01-02 to 2026-12-15. Headlines still missing
on the historical tape.

| Item | First Phase 3 run | After fixes |
|---|---|---|
| Bullish calls | 120 | 82 |
| Bearish calls | 0 | 8 |
| Neutral calls | 117 | 147 |
| 5-session hit rate | 31.5% | 27.6% |
| Directional 5-session hit rate | 42.4% on 118 | 42.7% on 89 |
| Paper equity | −46.24 | −154.42 |
| Fills | 169 | 175 |
| Live orders | None | None |

The 5-session hit rate fell because more calls are now neutral, and a
neutral call misses when the next five sessions move 2% or more. Directional
accuracy stayed near a coin flip. Paper equity worsened because inventory
surprise now trades and crash days are no longer bought. That is the book
the rules actually describe.

Phase 2 still has no sleeve that clears the costed gate. Phase 4 live size
stays blocked.

The later expert and quiet-week rebuild is in
[`EXPERT_QUIET_REBUILD.md`](EXPERT_QUIET_REBUILD.md).

## Reproduce

```bash
python cli.py energy-paper-replay --offline
python cli.py energy-paper-replay
python cli.py energy-phase4
pytest -q
```
