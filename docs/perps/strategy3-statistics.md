# Strategy 3, energy carry: statistics

![Cumulative P&L](charts/strategy3.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Carry, WTI, Brent and gas | Carry, all five energy markets | Gas slope against its usual level |
|---|---|---|---|
| From | 2010-09-30 | 2010-09-30 | 2013-06-28 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | $1,245 | -$5,299 | -$8,378 |
| Total return | 12.4% | -53.0% | -83.8% |
| Return a year | 0.9% | -5.5% | -15.9% |
| Volatility a year | 28.3% | 24.4% | 45.2% |
| Sharpe | 0.17 | -0.11 | -0.16 |
| Sharpe, low end of 95% range | -0.33 | -0.61 | -0.74 |
| Sharpe, high end of 95% range | 0.68 | 0.39 | 0.44 |
| Sortino | 0.25 | -0.15 | -0.22 |
| Return / worst fall | 0.02 | -0.08 | -0.17 |
| Worst fall | -57.4% | -67.5% | -93.8% |
| Longest time below a peak | 2,900 days | 2,900 days | 3,621 days |
| Worst day | -14.3% | -17.1% | -22.5% |
| 1-in-20 bad day | -2.3% | -1.8% | -3.9% |
| Best month | 17.2% | 13.3% | 58.8% |
| Worst month | -21.7% | -27.3% | -29.7% |
| Months up | 53% | 53% | 42% |
| Weeks up | 51% | 50% | 49% |
| Skew of daily returns | 0.03 | -0.72 | 0.25 |
| Time in the market | 100% | 100% | 100% |
| Turnover a year, x account | 6.6 | 8.5 | 8.6 |
| Fees and spread a year | 1.8% | 2.6% | 2.2% |
| Funding received a year | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 77 | 150 | 33 |
| Winning trades | 47% | 44% | 27% |
| Average win, bp | 1,450 | 1,247 | 1,058 |
| Average loss, bp | -1,394 | -1,341 | -1,138 |
| Profit factor | 1.03 | 0.80 | 0.27 |
| Median days held | 92.0 | 91.0 | 61.0 |
