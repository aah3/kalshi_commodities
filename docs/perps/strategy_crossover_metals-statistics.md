# Moving average crossover, metals: statistics

![Cumulative P&L](charts/strategy_crossover_metals.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Crossover alone | Crossover, RSI agrees | Crossover, RSI not stretched | Crossover, RSI pullback |
|---|---|---|---|---|
| From | 2005-03-08 | 2005-03-08 | 2005-03-08 | 2005-03-21 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | -$7,222 | -$6,774 | -$7,370 | -$6,513 |
| Total return | -72.2% | -67.7% | -73.7% | -65.1% |
| Return a year | -6.6% | -5.8% | -6.9% | -5.5% |
| Volatility a year | 28.6% | 28.4% | 28.4% | 21.8% |
| Sharpe | -0.09 | -0.07 | -0.11 | -0.15 |
| Sharpe, low end of 95% range | -0.53 | -0.51 | -0.55 | -0.60 |
| Sharpe, high end of 95% range | 0.33 | 0.36 | 0.32 | 0.31 |
| Sortino | -0.13 | -0.10 | -0.15 | -0.20 |
| Return / worst fall | -0.08 | -0.07 | -0.08 | -0.07 |
| Worst fall | -83.1% | -81.5% | -83.8% | -80.5% |
| Longest time below a peak | 6,440 days | 6,440 days | 6,440 days | 6,539 days |
| Worst day | -13.5% | -13.5% | -13.5% | -12.3% |
| 1-in-20 bad day | -2.5% | -2.5% | -2.5% | -1.8% |
| Best month | 22.7% | 22.7% | 22.7% | 21.8% |
| Worst month | -29.6% | -29.6% | -28.4% | -19.5% |
| Months up | 47% | 48% | 47% | 46% |
| Weeks up | 49% | 49% | 49% | 47% |
| Skew of daily returns | -0.23 | -0.24 | -0.26 | -0.43 |
| Time in the market | 100% | 100% | 100% | 93% |
| Turnover a year, x account | 20.5 | 18.7 | 20.6 | 20.5 |
| Fees and spread a year | 0.5% | 0.5% | 0.5% | 0.6% |
| Funding received a year | 0.00% | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 383 | 360 | 381 | 376 |
| Winning trades | 34% | 33% | 34% | 35% |
| Average win, bp | 899 | 959 | 900 | 725 |
| Average loss, bp | -544 | -557 | -533 | -423 |
| Profit factor | 0.71 | 0.74 | 0.70 | 0.76 |
| Median days held | 53.0 | 55.0 | 50.0 | 26.0 |
