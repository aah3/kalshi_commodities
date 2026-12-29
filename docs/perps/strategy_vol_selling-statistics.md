# Selling volatility on ETFs: statistics

![Cumulative P&L](charts/strategy_vol_selling.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Straddles, shares | Straddles, metals | Straddles, oil | Straddles, metals, high volatility only | Iron condors, shares | Iron condors, metals | Iron condors, oil | Iron condors, metals, high volatility only |
|---|---|---|---|---|---|---|---|---|
| From | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-19 | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-19 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | $666 | -$1,349 | -$6,418 | $1,135 | -$455 | -$4,815 | -$9,167 | -$986 |
| Total return | 6.7% | -13.5% | -64.2% | 11.4% | -4.5% | -48.1% | -91.7% | -9.9% |
| Return a year | 0.6% | -1.3% | -9.1% | 1.0% | -0.4% | -5.9% | -20.7% | -1.0% |
| Volatility a year | 7.8% | 9.7% | 18.4% | 7.5% | 7.0% | 8.9% | 18.6% | 6.4% |
| Sharpe | 0.12 | -0.09 | -0.42 | 0.17 | -0.03 | -0.64 | -1.15 | -0.12 |
| Sharpe, low end of 95% range | -0.43 | -0.66 | -0.94 | -0.39 | -0.57 | -1.16 | -1.59 | -0.64 |
| Sharpe, high end of 95% range | 0.79 | 0.55 | 0.22 | 0.81 | 0.64 | -0.05 | -0.66 | 0.52 |
| Sortino | 0.14 | -0.11 | -0.48 | 0.20 | -0.03 | -0.73 | -1.25 | -0.14 |
| Return / worst fall | 0.02 | -0.04 | -0.12 | 0.04 | -0.02 | -0.11 | -0.22 | -0.04 |
| Worst fall | -25.1% | -35.2% | -78.3% | -24.4% | -24.7% | -52.8% | -93.6% | -24.1% |
| Longest time below a peak | 2,303 days | 2,891 days | 3,836 days | 1,414 days | 2,303 days | 3,920 days | 3,836 days | 3,850 days |
| Worst day | -8.3% | -9.4% | -22.4% | -9.1% | -7.0% | -10.1% | -31.2% | -9.8% |
| 1-in-20 bad day | -0.1% | -0.1% | -0.3% | 0.00% | -0.08% | -0.1% | -0.3% | 0.00% |
| Best month | 4.7% | 5.8% | 9.0% | 5.8% | 3.9% | 5.1% | 5.3% | 5.1% |
| Worst month | -9.3% | -14.6% | -34.8% | -13.9% | -7.6% | -13.7% | -26.1% | -13.0% |
| Months up | 62% | 60% | 51% | 50% | 60% | 53% | 44% | 47% |
| Weeks up | 59% | 62% | 59% | 43% | 60% | 60% | 54% | 44% |
| Skew of daily returns | -6.32 | -5.59 | -8.51 | -9.07 | -4.57 | -6.28 | -11.61 | -10.94 |
| Time in the market | 100% | 100% | 100% | 68% | 100% | 100% | 100% | 68% |
| Turnover a year, x account | 0.9 | 1.0 | 1.7 | 0.5 | 0.4 | 0.5 | 0.8 | 0.2 |
| Fees and spread a year | 1.2% | 2.9% | 6.2% | 1.3% | 2.0% | 7.3% | 15.7% | 3.2% |
| Funding received a year | -0.00% | -0.00% | -0.00% | -0.00% | -0.00% | -0.00% | -0.00% | -0.00% |
| Trades opened and closed | 1,672 | 1,116 | 554 | 474 | 1,670 | 1,096 | 541 | 465 |
| Winning trades | 57% | 57% | 53% | 63% | 69% | 68% | 63% | 73% |
| Average win, bp | 5,039 | 5,088 | 4,841 | 5,197 | 8,433 | 7,121 | 5,725 | 7,356 |
| Average loss, bp | -6,517 | -7,744 | -7,825 | -8,296 | -19,907 | -25,799 | -26,289 | -24,522 |
| Profit factor | 1.04 | 0.92 | 0.66 | 1.13 | 0.97 | 0.63 | 0.33 | 0.86 |
| Median days held | 28.0 | 28.0 | 28.0 | 28.0 | 28.0 | 28.0 | 28.0 | 28.0 |
