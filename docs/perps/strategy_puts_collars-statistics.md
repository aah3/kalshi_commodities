# Selling puts and collars on share ETFs: statistics

![Cumulative P&L](charts/strategy_puts_collars.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Selling puts, every week | Selling puts, only after spikes | Collars, every week | Collars, only after spikes |
|---|---|---|---|---|
| From | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | $8,907 | $4,442 | $8,299 | $15,302 |
| Total return | 89.1% | 44.4% | 83.0% | 153.0% |
| Return a year | 6.1% | 3.5% | 5.8% | 9.0% |
| Volatility a year | 10.3% | 8.2% | 10.2% | 14.3% |
| Sharpe | 0.63 | 0.46 | 0.60 | 0.68 |
| Sharpe, low end of 95% range | 0.03 | -0.12 | 0.00 | 0.07 |
| Sharpe, high end of 95% range | 1.37 | 1.14 | 1.25 | 1.30 |
| Sortino | 0.82 | 0.63 | 0.87 | 1.01 |
| Return / worst fall | 0.25 | 0.14 | 0.26 | 0.30 |
| Worst fall | -24.9% | -24.9% | -22.1% | -30.2% |
| Longest time below a peak | 728 days | 1,169 days | 784 days | 784 days |
| Worst day | -10.3% | -9.3% | -8.0% | -8.0% |
| 1-in-20 bad day | 0.00% | 0.00% | -0.2% | -0.3% |
| Best month | 7.2% | 4.1% | 7.6% | 13.0% |
| Worst month | -10.6% | -8.7% | -8.2% | -10.6% |
| Months up | 74% | 62% | 64% | 65% |
| Weeks up | 68% | 39% | 59% | 58% |
| Skew of daily returns | -4.42 | -2.80 | 0.00 | 0.83 |
| Time with options open | 100% | 58% | 100% | 58% |
| Fees and spread a year | 0.5% | 0.3% | 0.6% | 0.3% |
| Return on the ETFs held a year, after their costs | -0.00% | -0.00% | 12.2% | 11.8% |
| Trades opened and closed | 1,672 | 173 | n/a | n/a |
| Winning trades | 77% | 79% | n/a | n/a |
| Average win, bp | 9,040 | 9,180 | n/a | n/a |
| Average loss, bp | -20,517 | -19,785 | n/a | n/a |
| Profit factor | 1.50 | 1.68 | n/a | n/a |
| Median days held | 28.0 | 28.0 | n/a | n/a |
