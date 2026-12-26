# Strategy 5, Sunday oil reopen: statistics

![Cumulative P&L](charts/strategy5.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | WTI: Binance stand-in, then Kalshi's quotes | Brent: Binance stand-in, then Kalshi's quotes |
|---|---|---|
| From | 2026-04-05 | 2026-04-05 |
| To | 2026-12-21 | 2026-12-21 |
| Net P&L on $10,000 | -$1,176 | -$1,162 |
| Total return | -11.8% | -11.6% |
| Return a year | -16.2% | -16.0% |
| Volatility a year | 5.8% | 5.9% |
| Sharpe | -2.98 | -2.93 |
| Sharpe, low end of 95% range | -4.44 | -4.28 |
| Sharpe, high end of 95% range | -1.34 | -1.19 |
| Sortino | -3.08 | -3.00 |
| Return / worst fall | -1.20 | -1.22 |
| Worst fall | -13.5% | -13.1% |
| Longest time below a peak | 259 days | 259 days |
| Worst day | -3.0% | -2.8% |
| 1-in-20 bad day | -0.5% | -0.4% |
| Best month | 0.09% | -0.08% |
| Worst month | -3.4% | -3.5% |
| Months up | 22% | 0% |
| Weeks up | 41% | 36% |
| Skew of daily returns | -5.41 | -5.44 |
| Time in the market | 1% | 1% |
| Turnover a year, x account | 107.4 | 99.3 |
| Fees and spread a year | 5.5% | 6.1% |
| Funding received a year | 0.00% | 0.00% |
| Trades opened and closed | 38 | 35 |
| Winning trades | 39% | 40% |
| Average win, bp | 29 | 30 |
| Average loss, bp | -73 | -78 |
| Profit factor | 0.25 | 0.25 |
| Median days held | 0.0 | 0.0 |
