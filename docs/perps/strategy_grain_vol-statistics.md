# Selling corn and soybean volatility, June 2010 to 2023: statistics

![Cumulative P&L](charts/strategy_grain_vol.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Straddles | Straddles, crash protection | All out-of-the-money options | Straddles over crop reports |
|---|---|---|---|---|
| From | 2010-08-27 | 2010-08-27 | 2010-08-27 | 2010-09-09 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-08 |
| Net P&L on $10,000 | -$331 | -$2,132 | $363 | $1,091 |
| Total return | -3.3% | -21.3% | 3.6% | 10.9% |
| Return a year | -0.3% | -1.8% | 0.3% | 0.8% |
| Volatility a year | 3.8% | 3.2% | 2.5% | 1.9% |
| Sharpe | -0.05 | -0.55 | 0.12 | 0.43 |
| Sharpe, low end of 95% range | -0.57 | -1.04 | -0.39 | -0.14 |
| Sharpe, high end of 95% range | 0.50 | -0.03 | 0.67 | 1.06 |
| Sortino | -0.06 | -0.70 | 0.15 | 0.57 |
| Return / worst fall | -0.01 | -0.07 | 0.03 | 0.28 |
| Worst fall | -17.9% | -26.4% | -8.1% | -2.8% |
| Longest time below a peak | 4,256 days | 4,256 days | 3,934 days | 2,194 days |
| Worst day | -2.5% | -2.4% | -1.9% | -2.6% |
| 1-in-20 bad day | -0.1% | -0.1% | -0.05% | 0.00% |
| Best month | 3.4% | 2.9% | 1.9% | 1.4% |
| Worst month | -3.6% | -3.4% | -2.2% | -2.6% |
| Months up | 51% | 44% | 54% | 64% |
| Weeks up | 53% | 47% | 58% | 15% |
| Skew of daily returns | -2.48 | -3.05 | -2.76 | -6.27 |
