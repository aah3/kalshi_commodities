# Selling put spreads on share ETFs: statistics

![Cumulative P&L](charts/strategy_put_spreads.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | 1 week to expiry | 2 weeks to expiry | 3 weeks to expiry | 4 weeks to expiry | 5 weeks to expiry | 6 weeks to expiry | 8 weeks to expiry |
|---|---|---|---|---|---|---|---|
| From | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | -$2,430 | $16,208 | $24,495 | $17,987 | $14,814 | $12,051 | $9,954 |
| Total return | -24.3% | 162.1% | 245.0% | 179.9% | 148.1% | 120.5% | 99.5% |
| Return a year | -2.6% | 9.4% | 12.2% | 10.1% | 8.8% | 7.6% | 6.6% |
| Volatility a year | 60.0% | 33.0% | 25.7% | 22.3% | 19.5% | 17.4% | 18.3% |
| Sharpe | 0.32 | 0.45 | 0.58 | 0.55 | 0.54 | 0.51 | 0.45 |
| Sharpe, low end of 95% range | -0.25 | -0.13 | -0.00 | -0.06 | -0.07 | -0.08 | -0.14 |
| Sharpe, high end of 95% range | 1.02 | 1.17 | 1.27 | 1.23 | 1.21 | 1.21 | 1.18 |
| Sortino | 0.34 | 0.53 | 0.73 | 0.69 | 0.69 | 0.66 | 0.56 |
| Return / worst fall | -0.03 | 0.13 | 0.27 | 0.24 | 0.24 | 0.25 | 0.18 |
| Worst fall | -95.6% | -71.0% | -45.9% | -42.6% | -37.0% | -30.1% | -36.3% |
| Longest time below a peak | 2,163 days | 1,197 days | 1,197 days | 833 days | 916 days | 916 days | 791 days |
| Worst day | -42.6% | -26.1% | -22.5% | -19.0% | -18.0% | -17.0% | -24.6% |
| 1-in-20 bad day | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| Best month | 31.0% | 14.6% | 13.1% | 11.7% | 11.3% | 12.0% | 20.6% |
| Worst month | -49.2% | -36.1% | -28.0% | -23.8% | -20.6% | -18.7% | -24.3% |
| Months up | 69% | 74% | 77% | 77% | 73% | 76% | 73% |
| Weeks up | 83% | 73% | 70% | 70% | 69% | 69% | 68% |
| Skew of daily returns | -7.15 | -5.56 | -4.18 | -4.15 | -3.62 | -4.18 | -6.39 |
| Time in the market | 100% | 100% | 100% | 100% | 100% | 100% | 99% |
| Turnover a year, x account | 3.4 | 1.7 | 1.1 | 0.8 | 0.6 | 0.5 | 0.4 |
| Fees and spread a year | 7.9% | 2.0% | 1.0% | 0.7% | 0.5% | 0.3% | 0.2% |
| Funding received a year | -0.00% | -0.00% | -0.00% | -0.00% | -0.00% | -0.00% | -0.00% |
| Trades opened and closed | 1,672 | 1,664 | 1,664 | 1,661 | 1,624 | 1,505 | 439 |
| Winning trades | 86% | 86% | 87% | 87% | 87% | 88% | 88% |
| Average win, bp | 10,213 | 9,853 | 9,876 | 9,816 | 9,877 | 9,914 | 9,795 |
| Average loss, bp | -55,185 | -47,448 | -48,970 | -46,922 | -45,574 | -46,842 | -46,441 |
| Profit factor | 0.99 | 1.08 | 1.20 | 1.25 | 1.31 | 1.40 | 1.42 |
| Median days held | 7.0 | 14.0 | 21.0 | 28.0 | 35.0 | 42.0 | 56.0 |
