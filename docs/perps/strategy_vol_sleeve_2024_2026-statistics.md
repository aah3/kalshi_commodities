# ETFs plus a small volatility sleeve, 2024 to 2026: statistics

![Cumulative P&L](charts/strategy_vol_sleeve_2024_2026.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | ETFs plus short VIX futures | ETFs plus put spreads | ETFs plus hedged straddles | ETFs plus all three |
|---|---|---|---|---|
| From | 2024-01-05 | 2024-01-05 | 2024-01-05 | 2024-01-05 |
| To | 2026-12-24 | 2026-12-24 | 2026-12-24 | 2026-12-24 |
| Net P&L on $10,000 | $3,861 | $4,703 | $4,716 | $4,477 |
| Total return | 38.6% | 47.0% | 47.2% | 44.8% |
| Return a year | 11.6% | 13.9% | 13.9% | 13.3% |
| Volatility a year | 19.8% | 20.4% | 18.5% | 20.0% |
| Sharpe | 0.66 | 0.74 | 0.80 | 0.73 |
| Sharpe, low end of 95% range | -0.54 | -0.44 | -0.39 | -0.47 |
| Sharpe, high end of 95% range | 1.86 | 1.99 | 2.05 | 1.98 |
| Sortino | 0.94 | 1.06 | 1.13 | 1.03 |
| Return / worst fall | 0.52 | 0.55 | 0.62 | 0.55 |
| Worst fall | -22.3% | -25.3% | -22.6% | -24.0% |
| Longest time below a peak | 231 days | 273 days | 259 days | 259 days |
| Worst day | -10.1% | -12.1% | -10.7% | -11.3% |
| 1-in-20 bad day | -0.3% | -0.3% | -0.3% | -0.4% |
| Best month | 15.4% | 15.9% | 14.9% | 15.6% |
| Worst month | -9.3% | -8.6% | -7.1% | -8.3% |
| Months up | 61% | 64% | 67% | 61% |
| Weeks up | 57% | 57% | 63% | 58% |
| Skew of daily returns | -0.79 | -1.30 | -1.35 | -1.25 |
