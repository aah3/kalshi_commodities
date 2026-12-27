# Copula pairs trading: statistics

![Cumulative P&L](charts/strategy_pairs_copula.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Copula, WTI against Brent | Copula, gold against silver | Copula, all five pairs |
|---|---|---|---|
| From | 2011-12-01 | 2007-10-01 | 2007-10-01 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-31 |
| Net P&L on $10,000 | $295 | -$2,883 | -$1,762 |
| Total return | 3.0% | -28.8% | -17.6% |
| Return a year | 0.2% | -2.1% | -1.2% |
| Volatility a year | 4.2% | 7.3% | 6.2% |
| Sharpe | 0.08 | -0.25 | -0.16 |
| Sharpe, low end of 95% range | -0.57 | -0.73 | -0.66 |
| Sharpe, high end of 95% range | 0.65 | 0.26 | 0.36 |
| Sortino | 0.12 | -0.34 | -0.23 |
| Return / worst fall | 0.02 | -0.05 | -0.04 |
| Worst fall | -12.8% | -42.6% | -33.3% |
| Longest time below a peak | 1,462 days | 5,572 days | 5,574 days |
| Worst day | -3.4% | -4.9% | -4.2% |
| 1-in-20 bad day | -0.2% | -0.5% | -0.4% |
| Best month | 6.4% | 9.9% | 9.9% |
| Worst month | -6.8% | -9.0% | -9.0% |
| Months up | 54% | 51% | 50% |
| Weeks up | 49% | 49% | 49% |
| Skew of daily returns | 3.38 | -0.42 | 0.35 |
| Time in the market | 92% | 91% | 98% |
| Turnover a year, x account | 9.0 | 7.2 | 7.3 |
| Fees and spread a year | 1.1% | 0.2% | 0.7% |
| Funding received a year | 0.00% | 0.00% | 0.00% |
