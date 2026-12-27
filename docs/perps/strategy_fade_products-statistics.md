# Against the first move after scheduled news, dated futures: statistics

![Cumulative P&L](charts/strategy_fade_products.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Gasoline and diesel futures, five days | For comparison: WTI, Brent and gas futures |
|---|---|---|
| From | 2023-12-29 | 2023-12-29 |
| To | 2026-12-24 | 2026-12-24 |
| Net P&L on $10,000 | -$1,689 | $3,274 |
| Total return | -16.9% | 32.7% |
| Return a year | -6.0% | 9.9% |
| Volatility a year | 19.6% | 16.9% |
| Sharpe | -0.22 | 0.65 |
| Sharpe, low end of 95% range | -1.34 | -0.28 |
| Sharpe, high end of 95% range | 0.98 | 1.63 |
| Sortino | -0.31 | 0.98 |
| Return / worst fall | -0.17 | 0.44 |
| Worst fall | -36.4% | -22.8% |
| Longest time below a peak | 862 days | 823 days |
| Worst day | -7.8% | -6.0% |
| 1-in-20 bad day | -1.2% | -1.1% |
| Best month | 11.0% | 12.6% |
| Worst month | -15.8% | -10.6% |
| Months up | 50% | 58% |
| Weeks up | 22% | 33% |
| Skew of daily returns | 0.08 | 0.65 |
| Time in the market | 30% | 36% |
| Turnover a year, x account | 31.6 | 27.1 |
| Fees and spread a year | 3.8% | 2.0% |
| Funding received a year | 0.00% | 0.00% |
| Trades opened and closed | 66 | 99 |
| Winning trades | 53% | 55% |
| Average win, bp | 346 | 447 |
| Average loss, bp | -428 | -339 |
| Profit factor | 0.82 | 1.47 |
| Median days held | 7.0 | 7.0 |
