# Sell 1 at-the-money SPY call, buy 2 higher, 2024 to 2026: statistics

![Cumulative P&L](charts/strategy_call_backspread_2024_2026.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Buy 2 at 0.30, 4 weeks, held | Buy 2 at 0.30, 13 weeks, held | Buy 2 at 0.30, 13 weeks, half-way | Buy 2 at 0.30, 13 weeks, half-way, calm only |
|---|---|---|---|---|
| From | 2024-01-05 | 2024-01-05 | 2024-01-05 | 2024-01-05 |
| To | 2026-12-24 | 2026-12-24 | 2026-12-24 | 2026-12-24 |
| Net P&L on $10,000 | -$100 | -$139 | $184 | -$46 |
| Total return | -1.0% | -1.4% | 1.8% | -0.5% |
| Return a year | -0.3% | -0.5% | 0.6% | -0.2% |
| Volatility a year | 3.1% | 2.5% | 2.1% | 1.2% |
| Sharpe | -0.10 | -0.18 | 0.30 | -0.13 |
| Sharpe, low end of 95% range | -1.58 | -1.33 | -1.00 | -1.26 |
| Sharpe, high end of 95% range | 0.93 | 0.96 | 1.29 | 1.02 |
| Sortino | -0.18 | -0.25 | 0.58 | -0.18 |
| Return / worst fall | -0.06 | -0.11 | 0.30 | -0.06 |
| Worst fall | -5.9% | -4.2% | -2.1% | -2.7% |
| Longest time below a peak | 1,049 days | 1,001 days | 308 days | 539 days |
| Worst day | -1.3% | -1.3% | -0.7% | -0.8% |
| 1-in-20 bad day | -0.1% | -0.1% | -0.09% | 0.00% |
| Best month | 3.1% | 2.2% | 2.0% | 0.7% |
| Worst month | -1.1% | -1.3% | -0.8% | -0.9% |
| Months up | 47% | 47% | 50% | 36% |
| Weeks up | 44% | 48% | 43% | 28% |
| Skew of daily returns | 8.93 | -0.42 | 6.66 | -1.31 |
