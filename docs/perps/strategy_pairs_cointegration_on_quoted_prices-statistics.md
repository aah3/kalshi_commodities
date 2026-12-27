# Cointegration on quoted prices pairs trading: statistics

![Cumulative P&L](charts/strategy_pairs_cointegration_on_quoted_prices.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Cointegration on quoted prices, WTI against Brent | Cointegration on quoted prices, three energy pairs |
|---|---|---|
| From | 2023-12-29 | 2023-12-29 |
| To | 2025-12-31 | 2026-12-24 |
| Net P&L on $10,000 | $0 | -$684 |
| Total return | 0.00% | -6.8% |
| Return a year | 0.00% | -2.3% |
| Volatility a year | 0.00% | 4.0% |
| Sharpe | n/a | -0.58 |
| Sharpe, low end of 95% range | n/a | -1.59 |
| Sharpe, high end of 95% range | n/a | 0.42 |
| Sortino | n/a | -0.76 |
| Return / worst fall | n/a | -0.23 |
| Worst fall | 0.00% | -10.1% |
| Longest time below a peak | 4 days | 721 days |
| Worst day | 0.00% | -1.9% |
| 1-in-20 bad day | 0.00% | -0.3% |
| Best month | 0.00% | 2.5% |
| Worst month | 0.00% | -4.2% |
| Months up | 0% | 19% |
| Weeks up | 0% | 22% |
| Skew of daily returns | 0.00 | -0.79 |
| Time in the market | 0% | 43% |
| Turnover a year, x account | 0.0 | 0.7 |
| Fees and spread a year | 0.00% | 0.4% |
| Funding received a year | 0.00% | 0.00% |
