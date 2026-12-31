# ETFs plus a small volatility sleeve, 2013 to 2023: statistics

![Cumulative P&L](charts/strategy_vol_sleeve_2013_2023.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | ETFs plus short VIX futures | ETFs plus put spreads | ETFs plus hedged straddles | ETFs plus all three |
|---|---|---|---|---|
| From | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | $36,098 | $30,637 | $29,220 | $33,553 |
| Total return | 361.0% | 306.4% | 292.2% | 335.5% |
| Return a year | 15.3% | 14.0% | 13.6% | 14.7% |
| Volatility a year | 20.2% | 20.8% | 19.2% | 20.5% |
| Sharpe | 0.81 | 0.73 | 0.76 | 0.77 |
| Sharpe, low end of 95% range | 0.20 | 0.14 | 0.16 | 0.17 |
| Sharpe, high end of 95% range | 1.46 | 1.40 | 1.45 | 1.45 |
| Sortino | 1.17 | 1.05 | 1.06 | 1.10 |
| Return / worst fall | 0.45 | 0.38 | 0.37 | 0.40 |
| Worst fall | -34.1% | -37.1% | -36.9% | -36.7% |
| Longest time below a peak | 784 days | 784 days | 784 days | 784 days |
| Worst day | -13.6% | -15.0% | -15.1% | -14.1% |
| 1-in-20 bad day | -0.3% | -0.3% | -0.2% | -0.3% |
| Best month | 15.4% | 16.4% | 15.2% | 16.0% |
| Worst month | -15.6% | -17.0% | -18.8% | -17.5% |
| Months up | 67% | 69% | 68% | 68% |
| Weeks up | 59% | 60% | 61% | 60% |
| Skew of daily returns | -0.44 | -0.77 | -1.74 | -1.03 |
