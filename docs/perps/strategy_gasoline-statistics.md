# Gasoline against crude by season: statistics

![Cumulative P&L](charts/strategy_gasoline.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | D, driving season | T, Teetor's months | S, same month in past years |
|---|---|---|---|
| From | 2023-12-29 | 2023-12-29 | 2013-02-28 |
| To | 2025-12-31 | 2026-12-24 | 2023-12-29 |
| Net P&L on $10,000 | -$33 | $73 | -$5,906 |
| Total return | -0.3% | 0.7% | -59.1% |
| Return a year | -0.2% | 0.2% | -7.9% |
| Volatility a year | 8.2% | 8.2% | 18.1% |
| Sharpe | 0.02 | 0.07 | -0.36 |
| Sharpe, low end of 95% range | -1.30 | -1.14 | -1.01 |
| Sharpe, high end of 95% range | 1.26 | 1.18 | 0.28 |
| Sortino | 0.03 | 0.10 | -0.51 |
| Return / worst fall | -0.02 | 0.01 | -0.12 |
| Worst fall | -7.5% | -19.5% | -64.7% |
| Longest time below a peak | 443 days | 405 days | 2,900 days |
| Worst day | -2.4% | -2.8% | -10.3% |
| 1-in-20 bad day | -0.7% | -0.6% | -1.5% |
| Best month | 6.4% | 5.6% | 14.8% |
| Worst month | -3.2% | -9.5% | -17.3% |
| Months up | 25% | 28% | 48% |
| Weeks up | 23% | 18% | 47% |
| Skew of daily returns | 0.33 | 0.79 | -0.15 |
| Time in the market | 41% | 33% | 100% |
| Turnover a year, x account | 8.1 | 8.0 | 22.5 |
| Fees and spread a year | 0.5% | 0.5% | 1.3% |
| Funding received a year | 0.00% | 0.00% | 0.00% |
