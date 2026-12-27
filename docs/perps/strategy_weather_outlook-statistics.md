# Weather, outlook: statistics

![Cumulative P&L](charts/strategy_weather_outlook.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Outlook, gas | Outlook, diesel | Outlook, oil |
|---|---|---|---|
| From | 2023-12-29 | 2011-01-19 | 2011-01-19 |
| To | 2025-12-31 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | -$5,171 | -$3,468 | -$3,506 |
| Total return | -51.7% | -34.7% | -35.1% |
| Return a year | -30.4% | -3.2% | -3.3% |
| Volatility a year | 26.0% | 20.6% | 26.8% |
| Sharpe | -1.27 | -0.06 | 0.01 |
| Sharpe, low end of 95% range | -2.67 | -0.58 | -0.54 |
| Sharpe, high end of 95% range | 0.14 | 0.52 | 0.55 |
| Sortino | -1.57 | -0.08 | 0.01 |
| Return / worst fall | -0.57 | -0.06 | -0.05 |
| Worst fall | -53.1% | -57.1% | -61.3% |
| Longest time below a peak | 733 days | 4,393 days | 1,879 days |
| Worst day | -8.2% | -21.2% | -14.4% |
| 1-in-20 bad day | -2.4% | -1.0% | -2.0% |
| Best month | 9.0% | 41.5% | 66.6% |
| Worst month | -23.3% | -25.5% | -28.4% |
| Months up | 21% | 19% | 38% |
| Weeks up | 17% | 14% | 29% |
| Skew of daily returns | -1.21 | -1.36 | 0.80 |
| Time in the market | 36% | 23% | 42% |
| Turnover a year, x account | 15.1 | 14.2 | 22.0 |
| Fees and spread a year | 1.6% | 2.3% | 2.0% |
| Funding received a year | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 19 | 59 | 303 |
| Winning trades | 26% | 47% | 47% |
| Average win, bp | 874 | 610 | 589 |
| Average loss, bp | -729 | -525 | -523 |
| Profit factor | 0.33 | 0.83 | 0.90 |
| Median days held | 10.0 | 13.0 | 16.0 |
