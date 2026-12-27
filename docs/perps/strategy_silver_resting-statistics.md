# Silver reversal with resting orders: statistics

![Cumulative P&L](charts/strategy_silver_resting.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Strict fills, the verdict | Best-case fills, information only | Market orders, information only |
|---|---|---|---|
| From | 2026-09-10 | 2026-09-10 | 2026-09-10 |
| To | 2026-12-26 | 2026-12-26 | 2026-12-26 |
| Net P&L on $10,000 | -$4,971 | -$4,778 | -$3,754 |
| Total return | -49.7% | -47.8% | -37.5% |
| Return a year | -90.5% | -89.2% | -80.1% |
| Volatility a year | 19.7% | 19.4% | 21.2% |
| Sharpe | -11.70 | -11.22 | -7.42 |
| Sharpe, low end of 95% range | -14.88 | -14.15 | -10.63 |
| Sharpe, high end of 95% range | -8.90 | -8.59 | -4.11 |
| Sortino | -10.17 | -9.88 | -7.39 |
| Return / worst fall | -1.79 | -1.83 | -2.06 |
| Worst fall | -50.5% | -48.7% | -38.8% |
| Longest time below a peak | 103 days | 103 days | 103 days |
| Worst day | -4.5% | -4.5% | -4.9% |
| 1-in-20 bad day | -2.6% | -2.3% | -2.3% |
| Best month | -6.3% | -6.4% | -3.0% |
| Worst month | -31.2% | -29.9% | -27.4% |
| Months up | 0% | 0% | 0% |
| Weeks up | 0% | 0% | 12% |
| Skew of daily returns | -1.23 | -1.29 | -1.36 |
| Time in the market | 11% | 11% | 12% |
| Turnover a year, x account | 5023.7 | 5096.9 | 8602.0 |
| Fees and spread a year | 21.9% | 21.5% | 217.7% |
| Funding received a year | 0.3% | 0.3% | 0.3% |
| Trades opened and closed | 1,031 | 1,051 | 1,254 |
| Winning trades | 48% | 49% | 48% |
| Average win, bp | 27 | 27 | 26 |
| Average loss, bp | -33 | -33 | -31 |
| Profit factor | 0.56 | 0.58 | 0.77 |
| Median days held | 0.0 | 0.0 | 0.0 |
