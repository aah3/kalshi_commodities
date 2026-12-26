# Strategy 2, hedged funding: statistics

![Cumulative P&L](charts/strategy2.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Hedged funding, gold | Hedged funding, BTC | Hedged funding, XRP |
|---|---|---|---|
| From | 2026-09-25 | 2026-06-18 | 2026-06-18 |
| To | 2026-12-23 | 2026-12-23 | 2026-12-23 |
| Net P&L on $10,000 | $42 | $60 | -$32 |
| Total return | 0.4% | 0.6% | -0.3% |
| Return a year | 1.7% | 1.2% | -0.6% |
| Volatility a year | 0.6% | 0.8% | 0.9% |
| Sharpe | 2.95 | 1.58 | -0.72 |
| Sharpe, low end of 95% range | -1.81 | -0.92 | -2.78 |
| Sharpe, high end of 95% range | 7.97 | 4.05 | 1.33 |
| Sortino | 4.65 | 2.40 | -0.96 |
| Return / worst fall | 12.85 | 2.87 | -0.89 |
| Worst fall | -0.1% | -0.4% | -0.7% |
| Longest time below a peak | 38 days | 56 days | 177 days |
| Worst day | -0.1% | -0.10% | -0.2% |
| 1-in-20 bad day | -0.03% | -0.07% | -0.09% |
| Best month | 0.5% | 0.5% | 0.4% |
| Worst month | -0.06% | -0.2% | -0.2% |
| Months up | 25% | 57% | 14% |
| Weeks up | 69% | 56% | 33% |
| Skew of daily returns | -0.22 | 0.09 | -0.27 |
| Time in the market | 100% | 94% | 72% |
| Turnover a year, x account | 11.2 | 7.9 | 10.9 |
| Fees and spread a year | 0.09% | 0.6% | 1.1% |
| Funding received a year | 6.2% | 5.5% | 3.6% |
