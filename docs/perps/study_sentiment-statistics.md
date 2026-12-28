# News score traded after the article's day: statistics

![Cumulative P&L](charts/study_sentiment.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | The paper's years, 2017 to 2019 | Later years, 2020 to 2023 |
|---|---|---|
| From | 2017-01-04 | 2020-01-03 |
| To | 2019-12-27 | 2023-12-16 |
| Net P&L on $10,000 | -$4,010 | -$3,450 |
| Total return | -40.1% | -34.5% |
| Return a year | -15.8% | -10.2% |
| Volatility a year | 23.9% | 51.5% |
| Sharpe | -0.60 | 0.06 |
| Sharpe, low end of 95% range | -1.76 | -0.86 |
| Sharpe, high end of 95% range | 0.69 | 1.04 |
| Sortino | -0.82 | 0.08 |
| Return / worst fall | -0.35 | -0.14 |
| Worst fall | -45.2% | -71.7% |
| Longest time below a peak | 1,081 days | 1,380 days |
| Worst day | -8.8% | -34.1% |
| 1-in-20 bad day | -2.2% | -3.0% |
| Best month | 11.2% | 24.3% |
| Worst month | -17.1% | -32.6% |
| Months up | 42% | 54% |
| Weeks up | 43% | 44% |
| Skew of daily returns | -0.09 | -0.67 |
| Time in the market | 74% | 75% |
| Turnover a year, x account | 215.8 | 228.4 |
| Fees and spread a year | 9.1% | 9.7% |
| Funding received a year | 0.00% | 0.00% |
| Trades opened and closed | 317 | 453 |
| Winning trades | 49% | 48% |
| Average win, bp | 161 | 280 |
| Average loss, bp | -178 | -255 |
| Profit factor | 0.82 | 0.91 |
| Median days held | 2.0 | 2.0 |
