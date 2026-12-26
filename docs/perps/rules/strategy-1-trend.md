# Strategy 1: trend following. Frozen rule

Written and committed on 2026-12-26, before any result was seen. Code:
`perps/trend.py` (signals) and `perps/strategy1.py` (test). If a rule here and the
code disagree, the run does not count.

## Rules tried: 2

**A. Trend, long or short.** Weekly, on the Friday close at 21:00 UTC.

- Signal: the average of the signs of the past 1, 3 and 12 calendar month returns. No position until a market has 12 months of history.
- Size: signal x 40% / yearly volatility of the past 60 daily returns, divided by the number of markets that have a signal. The 40% is from Moskowitz, Ooi and Pedersen (2012).
- Trades at the next daily candle's open: Friday 21:00 UTC for crypto, the next session for funds.

**B. Donchian ensemble, long or flat, crypto only.** Daily, from Zarattini, Pagani and Barbon (2025).

- Nine models with lookbacks 5, 10, 20, 30, 60, 90, 150, 250 and 360 days. Enter when the close is the highest of the lookback. Leave when it closes at or below a stop that starts at the channel's middle and only rises.
- Size: share of models that are long x 25% / yearly volatility of the past 90 days, capped at 2x, divided by the number of coins with 360 days of history. Volatility changes are ignored until they pass 20%.
- The paper trades up to 20 coins picked each month. This uses BTC, ETH and SOL only.

## Markets and data

| Group | Markets | History |
|---|---|---|
| Crypto | BTC, ETH, SOL | Binance perps, from 2020 |
| Energy | WTI, Brent, Henry Hub gas | Funds USO (2006), BNO (2010), UNG (2007) |
| Metals | Gold, silver | Funds GLD (2004), SLV (2006) |
| Together | All eight | As above |

Rule A is reported for the four groups and rule B for crypto: five readings.

The funds are a free stand-in for dated futures. They hold the futures or the metal,
so their return above Treasury bills already includes the cost of rolling. They
differ from a Kalshi perp in three ways: yearly fund costs of roughly 0.4% to 1%
remain in the return, USO spread its holdings along the curve from 2020, and they
trade only in US hours. The energy result also assumes that Kalshi funding equals
the slope of the futures curve, which is untested. **So a pass in energy or metals is
provisional until it is repeated on dated futures.**

## Costs

- Taker fees in and out, lowest FCM tier: 12 bp crypto, 2.4 energy, 0.72 metals.
- Kalshi's 90th-percentile spread. No extra slippage.
- Funding: Binance's own for crypto, zero extra for funds. Zero and stressed funding are also shown. Stressed makes every position pay the 90th percentile of a Kalshi day's funding every day; for funds that partly counts the curve twice, so it is shown but does not decide.
- Leverage at most 2x. Liquidation at Kalshi's current maintenance margin.
- $10,000 account. Cash earns nothing.

## Order of testing

1. **Cost check, data before 2024.** Price gains after funding must be at least twice the trading costs. If not, stop.
2. **2024 and 2025.** If the net return is not above zero, stop. 2026 stays closed for that reading.
3. **2026**, opened once.

## Pass mark, all required

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the yearly mean return for 2024-2026 is above zero (whole weeks resampled).
3. Net return for 2024-2026 still above zero at 1.5 times the costs.
4. Still above zero with any one market left out, and with the best month removed.
5. For crypto, 1 to 4 hold with zero funding too.

Comparisons shown, not part of the pass mark: doing nothing, buy and hold at the same
risk, and the same rule with random direction (200 draws).

## Known limits, stated in advance

- Data after a paper's publication counts most: 2012 for rule A, April 2025 for rule B.
- A strategy with a true Sharpe ratio of 1 has roughly an even chance of missing item 2 with three years of data. A fail means "not shown to work", not "shown to lose".
- 2026 prices were used in Stage 1 to compare Binance with Kalshi. No strategy return was computed on them.
