# Put spreads sold only in high volatility, 2024 to 2026: statistics

![Cumulative P&L](charts/check_put_spreads.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | 4, 5 and 6 weeks to expiry, SPY, QQQ and IWM |
|---|---|
| From | 2024-08-09 |
| To | 2026-12-24 |
| Net P&L on $10,000 | $1,031 |
| Total return | 10.3% |
| Return a year | 4.2% |
| Volatility a year | 7.7% |
| Sharpe | 0.58 |
| Sharpe, low end of 95% range | -0.66 |
| Sharpe, high end of 95% range | 1.93 |
| Sortino | 0.92 |
| Return / worst fall | 0.48 |
| Worst fall | -8.7% |
| Longest time below a peak | 48 days |
| Worst day | -4.3% |
| 1-in-20 bad day | -0.1% |
| Best month | 2.4% |
| Worst month | -0.6% |
| Months up | 76% |
| Weeks up | 48% |
| Skew of daily returns | 4.60 |
| Time in the market | 64% |
| Turnover a year, x account | 0.1 |
| Fees and spread a year | 0.03% |
| Funding received a year | -0.00% |
| Trades opened and closed | 185 |
| Winning trades | 91% |
| Average win, bp | 10,144 |
| Average loss, bp | -32,320 |
| Profit factor | 3.20 |
| Median days held | 35.0 |
