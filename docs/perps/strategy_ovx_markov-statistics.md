# OVX Markov regimes, following the past month: statistics

![Cumulative P&L](charts/strategy_ovx_markov.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Oil, spikes only, daily | Oil, spikes only, weekly | Energy, spikes only, daily | Energy, spikes only, weekly | Oil, always, daily | Oil, always, weekly | Energy, always, daily | Energy, always, weekly |
|---|---|---|---|---|---|---|---|---|
| From | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2011-05-02 | 2023-12-29 | 2011-05-02 | 2023-12-29 |
| To | 2025-12-31 | 2025-12-31 | 2025-12-31 | 2025-12-31 | 2023-12-29 | 2025-12-31 | 2023-12-29 | 2025-12-31 |
| Net P&L on $10,000 | -$2,158 | -$845 | -$1,797 | -$552 | $3,823 | -$2,845 | -$651 | -$1,143 |
| Total return | -21.6% | -8.5% | -18.0% | -5.5% | 38.2% | -28.4% | -6.5% | -11.4% |
| Return a year | -11.4% | -4.3% | -9.4% | -2.8% | 2.6% | -15.4% | -0.5% | -5.9% |
| Volatility a year | 17.8% | 17.7% | 13.4% | 13.4% | 37.9% | 39.4% | 29.5% | 30.4% |
| Sharpe | -0.60 | -0.16 | -0.67 | -0.15 | 0.26 | -0.23 | 0.13 | -0.05 |
| Sharpe, low end of 95% range | -1.82 | -1.26 | -1.87 | -1.32 | -0.30 | -1.61 | -0.44 | -1.55 |
| Sharpe, high end of 95% range | 0.61 | 0.84 | 0.48 | 0.86 | 0.83 | 1.09 | 0.71 | 1.36 |
| Sortino | -0.82 | -0.23 | -0.91 | -0.21 | 0.37 | -0.34 | 0.19 | -0.07 |
| Return / worst fall | -0.37 | -0.17 | -0.40 | -0.16 | 0.04 | -0.38 | -0.01 | -0.21 |
| Worst fall | -30.9% | -25.3% | -23.7% | -17.0% | -68.9% | -40.9% | -59.9% | -27.7% |
| Longest time below a peak | 516 days | 512 days | 516 days | 512 days | 1,448 days | 635 days | 1,815 days | 238 days |
| Worst day | -7.8% | -7.5% | -5.9% | -5.8% | -14.6% | -9.4% | -11.4% | -6.4% |
| 1-in-20 bad day | -1.3% | -0.7% | -0.8% | -0.6% | -3.1% | -3.2% | -2.5% | -2.5% |
| Best month | 12.9% | 7.7% | 8.5% | 8.3% | 62.5% | 31.0% | 45.7% | 22.3% |
| Worst month | -11.4% | -5.8% | -11.0% | -7.2% | -30.1% | -16.2% | -20.7% | -11.8% |
| Months up | 17% | 25% | 21% | 17% | 51% | 42% | 49% | 38% |
| Weeks up | 16% | 14% | 15% | 14% | 53% | 48% | 49% | 50% |
| Skew of daily returns | 0.06 | -0.10 | -0.37 | -0.05 | 0.42 | 0.44 | 0.36 | 0.61 |
| Time in the market | 17% | 17% | 17% | 17% | 100% | 100% | 100% | 100% |
| Turnover a year, x account | 47.3 | 19.5 | 42.4 | 17.9 | 55.4 | 42.1 | 57.8 | 38.1 |
| Fees and spread a year | 2.3% | 1.0% | 2.6% | 1.1% | 2.7% | 2.1% | 3.6% | 2.3% |
| Funding received a year | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 70 | 28 | 140 | 57 | 570 | 60 | 1,188 | 118 |
| Winning trades | 47% | 29% | 45% | 37% | 37% | 33% | 35% | 42% |
| Average win, bp | 181 | 398 | 251 | 452 | 509 | 368 | 599 | 610 |
| Average loss, bp | -231 | -223 | -271 | -299 | -299 | -290 | -339 | -385 |
| Profit factor | 0.61 | 0.69 | 0.67 | 0.80 | 1.04 | 0.61 | 0.99 | 0.87 |
| Median days held | 3.0 | 7.0 | 3.0 | 7.0 | 5.0 | 14.0 | 5.0 | 14.0 |
