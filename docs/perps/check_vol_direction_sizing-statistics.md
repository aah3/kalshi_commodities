# Calls and put spreads by regime, 2013 to 2023: statistics

![Cumulative P&L](charts/check_vol_direction_sizing.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Plain | Sized by regime |
|---|---|---|
| From | 2013-04-05 | 2013-04-05 |
| To | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | $3,284 | $3,609 |
| Total return | 32.8% | 36.1% |
| Return a year | 2.7% | 2.9% |
| Volatility a year | 4.5% | 5.0% |
| Sharpe | 0.62 | 0.60 |
| Sharpe, low end of 95% range | 0.01 | -0.00 |
| Sharpe, high end of 95% range | 1.20 | 1.16 |
| Sortino | 1.03 | 1.03 |
| Return / worst fall | 0.47 | 0.41 |
| Worst fall | -5.7% | -7.0% |
| Longest time below a peak | 644 days | 658 days |
| Worst day | -2.2% | -2.6% |
| 1-in-20 bad day | -0.2% | -0.2% |
| Best month | 3.4% | 4.0% |
| Worst month | -2.5% | -2.4% |
| Months up | 57% | 56% |
| Weeks up | 49% | 48% |
| Skew of daily returns | 2.68 | 3.20 |
| Time with options open | 100% | 100% |
| Fees and spread a year | 0.09% | 0.09% |
| Trades opened and closed | 1,650 | 1,650 |
| Winning trades | 25% | 25% |
| Average win, bp | 25,378 | 25,378 |
| Average loss, bp | -9,467 | -9,467 |
| Profit factor | 1.44 | 1.44 |
| Median days held | 28.0 | 28.0 |
