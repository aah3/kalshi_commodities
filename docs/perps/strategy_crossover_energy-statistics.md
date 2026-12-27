# Moving average crossover, energy: statistics

![Cumulative P&L](charts/strategy_crossover_energy.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Crossover alone | Crossover, RSI agrees | Crossover, RSI not stretched | Crossover, RSI pullback |
|---|---|---|---|---|
| From | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2010-10-19 |
| To | 2025-12-31 | 2025-12-31 | 2025-12-31 | 2023-12-29 |
| Net P&L on $10,000 | -$4,328 | -$4,183 | -$4,326 | $4,760 |
| Total return | -43.3% | -41.8% | -43.3% | 47.6% |
| Return a year | -24.6% | -23.7% | -24.6% | 3.0% |
| Volatility a year | 31.8% | 31.5% | 31.8% | 23.5% |
| Sharpe | -0.74 | -0.71 | -0.73 | 0.24 |
| Sharpe, low end of 95% range | -2.18 | -2.16 | -2.18 | -0.26 |
| Sharpe, high end of 95% range | 0.64 | 0.69 | 0.64 | 0.80 |
| Sortino | -1.04 | -1.01 | -1.04 | 0.35 |
| Return / worst fall | -0.48 | -0.48 | -0.48 | 0.07 |
| Worst fall | -51.2% | -49.7% | -51.2% | -45.1% |
| Longest time below a peak | 635 days | 635 days | 635 days | 2,046 days |
| Worst day | -6.9% | -6.8% | -6.9% | -16.0% |
| 1-in-20 bad day | -2.7% | -2.7% | -2.7% | -1.8% |
| Best month | 21.8% | 21.8% | 21.8% | 35.3% |
| Worst month | -15.1% | -13.4% | -15.1% | -21.5% |
| Months up | 29% | 25% | 29% | 52% |
| Weeks up | 44% | 44% | 44% | 50% |
| Skew of daily returns | 0.59 | 0.65 | 0.59 | -0.37 |
| Time in the market | 100% | 100% | 100% | 97% |
| Turnover a year, x account | 17.4 | 16.9 | 17.4 | 13.8 |
| Fees and spread a year | 3.5% | 3.5% | 3.5% | 2.5% |
| Funding received a year | 0.00% | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 62 | 60 | 62 | 344 |
| Winning trades | 32% | 35% | 32% | 36% |
| Average win, bp | 526 | 498 | 526 | 1,012 |
| Average loss, bp | -612 | -635 | -612 | -536 |
| Profit factor | 0.32 | 0.33 | 0.32 | 1.10 |
| Median days held | 49.0 | 50.5 | 49.0 | 28.0 |
