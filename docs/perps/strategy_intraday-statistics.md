# Strategies 4 and 6, gas report day and oil's last half hour: statistics

![Cumulative P&L](charts/strategy_intraday.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Gas, report day, 2019 to 2023 | Oil W, report days, 2010 to 2023 | Oil O, other days, 2010 to 2023 |
|---|---|---|---|
| From | 2019-01-10 | 2010-06-09 | 2010-06-08 |
| To | 2023-12-28 | 2023-12-20 | 2023-12-22 |
| Net P&L on $10,000 | -$2,392 | -$4,448 | -$8,556 |
| Total return | -23.9% | -44.5% | -85.6% |
| Return a year | -5.4% | -4.3% | -13.3% |
| Volatility a year | 13.6% | 1.8% | 3.4% |
| Sharpe | -0.34 | -2.46 | -4.24 |
| Sharpe, low end of 95% range | -1.21 | -2.92 | -5.39 |
| Sharpe, high end of 95% range | 0.59 | -2.00 | -3.24 |
| Sortino | -0.46 | -2.74 | -5.45 |
| Return / worst fall | -0.15 | -0.10 | -0.16 |
| Worst fall | -36.6% | -44.7% | -85.6% |
| Longest time below a peak | 1,512 days | 4,942 days | 4,942 days |
| Worst day | -6.1% | -2.3% | -1.8% |
| 1-in-20 bad day | -0.5% | -0.1% | -0.3% |
| Best month | 14.8% | 0.9% | 4.1% |
| Worst month | -9.3% | -2.8% | -3.9% |
| Months up | 43% | 14% | 6% |
| Weeks up | 44% | 21% | 11% |
| Skew of daily returns | -0.55 | -5.79 | 3.93 |
| Time in the market | 1% | 0% | 1% |
| Turnover a year, x account | 96.7 | 89.0 | 344.3 |
| Fees and spread a year | 7.8% | 3.8% | 14.6% |
| Funding received a year | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 240 | 602 | 2,330 |
| Winning trades | 48% | 25% | 25% |
| Average win, bp | 145 | 16 | 16 |
| Average loss, bp | -150 | -18 | -16 |
| Profit factor | 0.87 | 0.28 | 0.30 |
| Median days held | 0.1 | 0.0 | 0.0 |
