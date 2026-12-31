# Sell 1 at-the-money SPY call, buy 2 higher, 2013 to 2023: statistics

![Cumulative P&L](charts/strategy_call_backspread_2013_2023.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Buy 2 at 0.30, 4 weeks, held | Buy 2 at 0.30, 13 weeks, held | Buy 2 at 0.30, 13 weeks, half-way | Buy 2 at 0.30, 13 weeks, half-way, calm only |
|---|---|---|---|---|
| From | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | -$61 | -$631 | $167 | -$488 |
| Total return | -0.6% | -6.3% | 1.7% | -4.9% |
| Return a year | -0.06% | -0.6% | 0.2% | -0.5% |
| Volatility a year | 4.3% | 4.1% | 2.7% | 1.6% |
| Sharpe | 0.01 | -0.13 | 0.07 | -0.28 |
| Sharpe, low end of 95% range | -0.59 | -0.72 | -0.57 | -0.89 |
| Sharpe, high end of 95% range | 0.61 | 0.47 | 0.62 | 0.30 |
| Sortino | 0.01 | -0.20 | 0.12 | -0.42 |
| Return / worst fall | -0.00 | -0.05 | 0.02 | -0.07 |
| Worst fall | -14.6% | -13.4% | -6.6% | -6.6% |
| Longest time below a peak | 1,428 days | 2,352 days | 2,506 days | 3,878 days |
| Worst day | -6.0% | -3.8% | -2.1% | -1.5% |
| 1-in-20 bad day | -0.1% | -0.1% | -0.10% | -0.04% |
| Best month | 3.8% | 4.3% | 3.3% | 3.3% |
| Worst month | -5.7% | -3.8% | -1.5% | -1.9% |
| Months up | 50% | 47% | 43% | 28% |
| Weeks up | 46% | 44% | 42% | 24% |
| Skew of daily returns | -2.58 | 2.63 | 7.84 | 1.74 |
