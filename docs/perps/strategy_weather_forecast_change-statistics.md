# Weather, forecast change: statistics

![Cumulative P&L](charts/strategy_weather_forecast_change.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Forecast change, gas | Forecast change, diesel | Forecast change, oil |
|---|---|---|---|
| From | 2011-01-21 | 2011-01-20 | 2011-01-21 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | -$5,612 | -$7,837 | -$3,875 |
| Total return | -56.1% | -78.4% | -38.8% |
| Return a year | -6.2% | -11.2% | -3.7% |
| Volatility a year | 20.2% | 13.9% | 20.2% |
| Sharpe | -0.22 | -0.78 | -0.09 |
| Sharpe, low end of 95% range | -0.76 | -1.28 | -0.64 |
| Sharpe, high end of 95% range | 0.29 | -0.22 | 0.47 |
| Sortino | -0.31 | -1.03 | -0.12 |
| Return / worst fall | -0.10 | -0.14 | -0.07 |
| Worst fall | -60.6% | -78.6% | -53.8% |
| Longest time below a peak | 4,721 days | 4,726 days | 4,721 days |
| Worst day | -11.8% | -8.8% | -16.4% |
| 1-in-20 bad day | -1.0% | -0.2% | -0.9% |
| Best month | 25.3% | 14.8% | 17.2% |
| Worst month | -15.9% | -15.3% | -18.5% |
| Months up | 37% | 18% | 36% |
| Weeks up | 25% | 13% | 28% |
| Skew of daily returns | 0.49 | -0.82 | -0.77 |
| Time in the market | 21% | 11% | 21% |
| Turnover a year, x account | 99.6 | 87.4 | 135.6 |
| Fees and spread a year | 8.1% | 9.6% | 7.8% |
| Funding received a year | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 620 | 328 | 1,860 |
| Winning trades | 47% | 45% | 49% |
| Average win, bp | 230 | 145 | 170 |
| Average loss, bp | -225 | -166 | -165 |
| Profit factor | 0.87 | 0.56 | 0.91 |
| Median days held | 1.0 | 1.0 | 1.0 |
