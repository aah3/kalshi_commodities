# Trading the VIX futures curve, 2011 to 2023: statistics

![Cumulative P&L](charts/strategy_vix_curve.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Short, out when inverted | Short, long when inverted | Short with share risk hedged | Short only when VIX is falling |
|---|---|---|---|---|
| From | 2011-01-05 | 2011-01-05 | 2011-01-05 | 2011-01-05 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | $9,481 | $11,668 | $1,801 | $6,038 |
| Total return | 94.8% | 116.7% | 18.0% | 60.4% |
| Return a year | 5.3% | 6.1% | 1.3% | 3.7% |
| Volatility a year | 5.9% | 6.9% | 3.4% | 5.0% |
| Sharpe | 0.90 | 0.90 | 0.39 | 0.75 |
| Sharpe, low end of 95% range | 0.40 | 0.39 | -0.12 | 0.24 |
| Sharpe, high end of 95% range | 1.46 | 1.45 | 0.92 | 1.30 |
| Sortino | 1.19 | 1.26 | 0.53 | 0.98 |
| Return / worst fall | 0.72 | 0.68 | 0.11 | 0.58 |
| Worst fall | -7.3% | -9.1% | -11.4% | -6.3% |
| Longest time below a peak | 547 days | 579 days | 2,045 days | 435 days |
| Worst day | -3.1% | -3.1% | -2.1% | -3.1% |
| 1-in-20 bad day | -0.5% | -0.6% | -0.3% | -0.4% |
| Best month | 3.5% | 9.7% | 2.5% | 3.5% |
| Worst month | -3.2% | -4.8% | -2.7% | -3.7% |
| Months up | 64% | 66% | 57% | 58% |
| Weeks up | 60% | 62% | 51% | 53% |
| Skew of daily returns | -1.29 | -0.17 | -0.82 | -1.68 |
| Time in the market | 83% | 91% | 81% | 75% |
| Turnover a year, x account | 1.9 | 3.1 | 8.0 | 2.3 |
| Fees and spread a year | 0.2% | 0.3% | 0.2% | 0.2% |
| Funding received a year | -0.3% | -0.3% | -0.3% | -0.2% |
| Trades opened and closed | 78 | 155 | n/a | 115 |
| Winning trades | 46% | 44% | n/a | 50% |
| Average win, bp | 2,161 | 1,665 | n/a | 1,479 |
| Average loss, bp | -700 | -640 | n/a | -779 |
| Profit factor | 2.68 | 2.10 | n/a | 1.97 |
| Median days held | 15.0 | 5.0 | n/a | 22.0 |
