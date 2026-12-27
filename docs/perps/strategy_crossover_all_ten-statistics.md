# Moving average crossover, all ten: statistics

![Cumulative P&L](charts/strategy_crossover_all_ten.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Crossover alone | Crossover, RSI agrees | Crossover, RSI not stretched | Crossover, RSI pullback |
|---|---|---|---|---|
| From | 2005-03-08 | 2005-03-08 | 2005-03-08 | 2005-03-21 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | -$4,037 | -$3,378 | -$4,195 | -$2,657 |
| Total return | -40.4% | -33.8% | -41.9% | -26.6% |
| Return a year | -2.7% | -2.2% | -2.8% | -1.6% |
| Volatility a year | 26.6% | 26.4% | 26.4% | 20.0% |
| Sharpe | 0.03 | 0.05 | 0.02 | 0.02 |
| Sharpe, low end of 95% range | -0.41 | -0.39 | -0.42 | -0.42 |
| Sharpe, high end of 95% range | 0.45 | 0.48 | 0.47 | 0.46 |
| Sortino | 0.04 | 0.07 | 0.03 | 0.03 |
| Return / worst fall | -0.03 | -0.03 | -0.04 | -0.02 |
| Worst fall | -78.8% | -77.3% | -79.6% | -67.1% |
| Longest time below a peak | 6,440 days | 6,440 days | 6,440 days | 6,539 days |
| Worst day | -13.5% | -13.5% | -13.5% | -10.3% |
| 1-in-20 bad day | -2.2% | -2.1% | -2.1% | -1.6% |
| Best month | 22.7% | 22.7% | 22.7% | 21.8% |
| Worst month | -29.6% | -29.6% | -28.4% | -19.5% |
| Months up | 50% | 51% | 50% | 47% |
| Weeks up | 48% | 49% | 49% | 49% |
| Skew of daily returns | -0.29 | -0.29 | -0.36 | -0.15 |
| Time in the market | 100% | 100% | 100% | 95% |
| Turnover a year, x account | 18.4 | 16.9 | 18.4 | 18.5 |
| Fees and spread a year | 1.4% | 1.4% | 1.4% | 1.3% |
| Funding received a year | 0.00% | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 732 | 689 | 731 | 726 |
| Winning trades | 35% | 36% | 35% | 35% |
| Average win, bp | 1,132 | 1,168 | 1,135 | 863 |
| Average loss, bp | -604 | -636 | -596 | -474 |
| Profit factor | 0.88 | 0.90 | 0.87 | 0.93 |
| Median days held | 53.5 | 55.0 | 52.0 | 27.0 |
