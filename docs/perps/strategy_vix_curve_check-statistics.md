# Trading the VIX futures curve, 2024 to 2026: statistics

![Cumulative P&L](charts/strategy_vix_curve_check.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Short, out when inverted | Short, long when inverted | Short with share risk hedged | Short only when VIX is falling |
|---|---|---|---|---|
| From | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| To | 2026-12-24 | 2026-12-24 | 2026-12-24 | 2026-12-24 |
| Net P&L on $10,000 | -$257 | -$869 | -$1,161 | -$595 |
| Total return | -2.6% | -8.7% | -11.6% | -6.0% |
| Return a year | -0.9% | -3.0% | -4.0% | -2.0% |
| Volatility a year | 6.7% | 7.8% | 4.1% | 5.1% |
| Sharpe | -0.10 | -0.36 | -0.99 | -0.38 |
| Sharpe, low end of 95% range | -0.96 | -1.31 | -1.89 | -1.26 |
| Sharpe, high end of 95% range | 1.01 | 0.77 | -0.06 | 0.61 |
| Sortino | -0.11 | -0.44 | -1.16 | -0.47 |
| Return / worst fall | -0.08 | -0.20 | -0.27 | -0.18 |
| Worst fall | -11.0% | -15.2% | -15.2% | -11.0% |
| Longest time below a peak | 895 days | 895 days | 1,080 days | 895 days |
| Worst day | -5.2% | -5.3% | -3.7% | -2.9% |
| 1-in-20 bad day | -0.5% | -0.6% | -0.3% | -0.4% |
| Best month | 2.1% | 2.1% | 2.0% | 2.1% |
| Worst month | -5.2% | -8.4% | -6.5% | -3.8% |
| Months up | 58% | 58% | 42% | 50% |
| Weeks up | 55% | 57% | 49% | 52% |
| Skew of daily returns | -4.25 | -2.92 | -5.69 | -2.45 |
| Time in the market | 90% | 99% | 90% | 79% |
| Turnover a year, x account | 2.1 | 3.4 | 9.8 | 2.5 |
| Fees and spread a year | 0.2% | 0.3% | 0.3% | 0.2% |
| Funding received a year | -0.3% | -0.3% | -0.3% | -0.2% |
| Trades opened and closed | 21 | 41 | n/a | 30 |
| Winning trades | 33% | 34% | n/a | 30% |
| Average win, bp | 1,657 | 1,112 | n/a | 1,653 |
| Average loss, bp | -1,125 | -971 | n/a | -1,023 |
| Profit factor | 0.73 | 0.59 | n/a | 0.71 |
| Median days held | 15.0 | 4.0 | n/a | 12.0 |
