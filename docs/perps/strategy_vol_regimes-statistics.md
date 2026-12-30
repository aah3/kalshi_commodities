# Options by volatility regime: statistics

![Cumulative P&L](charts/strategy_vol_regimes.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Put spread, always | Regime options | Put spread plus regime options | Same, closed when the regime changes | Own volatility when low, sell when high | Paid-for call, cheaper put | Shares, insured when high |
|---|---|---|---|---|---|---|---|
| From | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | $2,480 | -$2,109 | -$169 | -$67 | $2,846 | $542 | $16,675 |
| Total return | 24.8% | -21.1% | -1.7% | -0.7% | 28.5% | 5.4% | 166.8% |
| Return a year | 2.1% | -2.2% | -0.2% | -0.06% | 2.4% | 0.5% | 9.6% |
| Volatility a year | 3.6% | 6.0% | 4.6% | 4.5% | 4.0% | 5.2% | 14.3% |
| Sharpe | 0.60 | -0.34 | -0.01 | 0.01 | 0.61 | 0.12 | 0.71 |
| Sharpe, low end of 95% range | 0.00 | -0.99 | -0.61 | -0.58 | 0.00 | -0.51 | 0.09 |
| Sharpe, high end of 95% range | 1.28 | 0.23 | 0.59 | 0.60 | 1.25 | 0.71 | 1.35 |
| Sortino | 0.78 | -0.51 | -0.02 | 0.01 | 0.90 | 0.18 | 1.06 |
| Return / worst fall | 0.27 | -0.07 | -0.01 | -0.00 | 0.28 | 0.03 | 0.40 |
| Worst fall | -7.7% | -32.5% | -23.6% | -22.5% | -8.4% | -19.6% | -23.7% |
| Longest time below a peak | 728 days | 1,484 days | 2,163 days | 2,163 days | 784 days | 2,163 days | 784 days |
| Worst day | -3.2% | -4.9% | -2.5% | -2.4% | -2.7% | -2.5% | -8.4% |
| 1-in-20 bad day | 0.00% | -0.3% | -0.2% | -0.2% | -0.1% | -0.2% | -0.4% |
| Best month | 2.4% | 5.4% | 4.6% | 4.6% | 4.2% | 5.4% | 9.3% |
| Worst month | -4.1% | -4.5% | -3.4% | -3.5% | -4.1% | -3.3% | -12.1% |
| Months up | 75% | 38% | 47% | 46% | 60% | 47% | 66% |
| Weeks up | 70% | 38% | 44% | 44% | 54% | 45% | 58% |
| Skew of daily returns | -3.05 | 2.26 | 0.86 | 0.93 | 0.03 | 1.11 | 0.27 |
| Time with options open | 100% | 100% | 100% | 100% | 100% | 100% | 53% |
| Fees and spread a year | 0.1% | 0.08% | 0.2% | 0.2% | 0.09% | 0.2% | 0.02% |
| Return on the ETFs held a year | -0.00% | -0.00% | -0.00% | -0.00% | -0.00% | -0.00% | 11.7% |
| Trades opened and closed | 1,661 | 1,649 | 1,643 | 1,643 | 1,647 | 1,644 | 695 |
| Winning trades | 0% | 27% | 31% | 31% | 20% | 31% | 16% |
| Average win, bp | n/a | 26,374 | 74,602 | 73,753 | 25,520 | 79,206 | 28,862 |
| Average loss, bp | n/a | -9,604 | -23,094 | -22,486 | -9,458 | -23,014 | -9,761 |
| Profit factor | n/a | 0.79 | 0.98 | 1.00 | 1.40 | 1.06 | 0.53 |
| Median days held | 28.0 | 28.0 | 28.0 | 28.0 | 28.0 | 28.0 | 28.0 |
