# Cointegration pairs trading: statistics

![Cumulative P&L](charts/strategy_pairs_cointegration.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Cointegration, WTI against Brent | Cointegration, gold against silver | Cointegration, all five pairs |
|---|---|---|---|
| From | 2011-12-01 | 2023-12-29 | 2007-10-01 |
| To | 2023-12-29 | 2025-12-31 | 2023-12-31 |
| Net P&L on $10,000 | -$47 | -$11 | -$394 |
| Total return | -0.5% | -0.1% | -3.9% |
| Return a year | -0.04% | -0.06% | -0.2% |
| Volatility a year | 0.2% | 0.5% | 0.9% |
| Sharpe | -0.21 | -0.10 | -0.27 |
| Sharpe, low end of 95% range | -0.75 | -1.76 | -0.73 |
| Sharpe, high end of 95% range | 0.36 | 1.48 | 0.15 |
| Sortino | -0.27 | -0.15 | -0.39 |
| Return / worst fall | -0.04 | -0.05 | -0.06 |
| Worst fall | -1.0% | -1.1% | -4.3% |
| Longest time below a peak | 2,453 days | 581 days | 5,616 days |
| Worst day | -0.2% | -0.2% | -0.5% |
| 1-in-20 bad day | 0.00% | -0.02% | -0.04% |
| Best month | 0.2% | 0.7% | 0.9% |
| Worst month | -0.2% | -0.5% | -1.3% |
| Months up | 3% | 8% | 23% |
| Weeks up | 3% | 9% | 19% |
| Skew of daily returns | -4.25 | 0.01 | 1.72 |
| Time in the market | 6% | 18% | 37% |
| Turnover a year, x account | 0.1 | 0.2 | 0.3 |
| Fees and spread a year | 0.02% | 0.00% | 0.04% |
| Funding received a year | 0.00% | 0.00% | -0.01% |
