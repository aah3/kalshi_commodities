# Weather, season so far: statistics

![Cumulative P&L](charts/strategy_weather_season_so_far.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Season so far, gas | Season so far, diesel | Season so far, oil |
|---|---|---|---|
| From | 2010-09-27 | 2010-11-30 | 2010-09-27 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | -$1,064 | -$3,868 | $704 |
| Total return | -10.6% | -38.7% | 7.0% |
| Return a year | -0.8% | -3.7% | 0.5% |
| Volatility a year | 32.6% | 25.2% | 30.2% |
| Sharpe | 0.14 | -0.02 | 0.17 |
| Sharpe, low end of 95% range | -0.40 | -0.61 | -0.38 |
| Sharpe, high end of 95% range | 0.64 | 0.54 | 0.67 |
| Sortino | 0.20 | -0.03 | 0.24 |
| Return / worst fall | -0.01 | -0.06 | 0.01 |
| Worst fall | -58.6% | -66.0% | -65.2% |
| Longest time below a peak | 4,725 days | 4,361 days | 3,318 days |
| Worst day | -12.0% | -20.4% | -12.9% |
| 1-in-20 bad day | -2.7% | -1.8% | -2.5% |
| Best month | 28.7% | 45.6% | 65.3% |
| Worst month | -27.3% | -29.5% | -29.8% |
| Months up | 38% | 21% | 45% |
| Weeks up | 29% | 17% | 30% |
| Skew of daily returns | 0.65 | 0.30 | 0.60 |
| Time in the market | 58% | 34% | 58% |
| Turnover a year, x account | 7.7 | 6.3 | 10.7 |
| Fees and spread a year | 1.1% | 1.4% | 1.0% |
| Funding received a year | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 54 | 28 | 162 |
| Winning trades | 54% | 43% | 52% |
| Average win, bp | 1,031 | 1,100 | 967 |
| Average loss, bp | -1,194 | -806 | -972 |
| Profit factor | 0.95 | 0.78 | 1.01 |
| Median days held | 33.0 | 58.5 | 33.0 |
