# Options by rising and falling volatility: statistics

![Cumulative P&L](charts/strategy_vol_direction.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Regime options | Put spread plus regime options | Same, closed when the regime changes | Calls when falling, put spread sold when rising | Paid-for call, cheaper put | Shares, insured when rising | Sell only when falling |
|---|---|---|---|---|---|---|---|
| From | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | -$257 | $2,109 | $835 | $3,284 | $2,738 | $19,455 | $1,242 |
| Total return | -2.6% | 21.1% | 8.3% | 32.8% | 27.4% | 194.5% | 12.4% |
| Return a year | -0.2% | 1.8% | 0.7% | 2.7% | 2.3% | 10.6% | 1.1% |
| Volatility a year | 5.0% | 5.1% | 4.7% | 4.5% | 5.0% | 15.7% | 5.6% |
| Sharpe | -0.02 | 0.37 | 0.18 | 0.62 | 0.47 | 0.72 | 0.22 |
| Sharpe, low end of 95% range | -0.66 | -0.25 | -0.45 | 0.01 | -0.11 | 0.10 | -0.38 |
| Sharpe, high end of 95% range | 0.54 | 0.95 | 0.75 | 1.20 | 1.04 | 1.36 | 0.82 |
| Sortino | -0.04 | 0.58 | 0.28 | 1.03 | 0.75 | 1.07 | 0.34 |
| Return / worst fall | -0.02 | 0.13 | 0.07 | 0.47 | 0.17 | 0.35 | 0.08 |
| Worst fall | -12.0% | -14.0% | -10.3% | -5.7% | -13.2% | -30.2% | -14.4% |
| Longest time below a peak | 2,422 days | 819 days | 2,157 days | 644 days | 784 days | 784 days | 1,247 days |
| Worst day | -5.0% | -2.7% | -2.7% | -2.2% | -2.7% | -9.0% | -5.0% |
| 1-in-20 bad day | -0.2% | -0.2% | -0.1% | -0.2% | -0.1% | -0.3% | -0.2% |
| Best month | 3.3% | 4.1% | 4.2% | 3.4% | 4.1% | 13.6% | 4.1% |
| Worst month | -3.2% | -4.1% | -4.2% | -2.5% | -4.0% | -13.6% | -3.9% |
| Months up | 44% | 52% | 46% | 57% | 53% | 65% | 51% |
| Weeks up | 39% | 49% | 46% | 49% | 49% | 58% | 46% |
| Skew of daily returns | 1.70 | 1.57 | 2.10 | 2.68 | 1.80 | 0.34 | 0.77 |
| Time with options open | 100% | 100% | 100% | 100% | 100% | 79% | 100% |
| Fees and spread a year | 0.08% | 0.2% | 0.3% | 0.09% | 0.2% | 0.02% | 0.2% |
| Return on the ETFs held a year | -0.00% | -0.00% | -0.00% | -0.00% | -0.00% | 11.4% | -0.00% |
| Trades opened and closed | 1,654 | 1,648 | 1,648 | 1,650 | 1,649 | 482 | 1,652 |
| Winning trades | 29% | 33% | 32% | 25% | 33% | 14% | 33% |
| Average win, bp | 25,991 | 83,396 | 69,719 | 25,378 | 85,507 | 29,626 | 85,339 |
| Average loss, bp | -9,598 | -27,084 | -26,319 | -9,467 | -27,096 | -9,841 | -26,874 |
| Profit factor | 0.97 | 1.26 | 1.12 | 1.44 | 1.30 | 0.50 | 1.12 |
| Median days held | 28.0 | 28.0 | 15.0 | 28.0 | 28.0 | 28.0 | 28.0 |
