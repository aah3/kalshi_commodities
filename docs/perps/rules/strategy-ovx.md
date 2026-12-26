# OVX risk-on/risk-off. Frozen rule

Written and committed on 2026-12-26, before any strategy result was seen. Code:
`perps/fear.py` (signals) and `perps/strategy_ovx.py` (test). If a rule here and the
code disagree, the run does not count.

OVX is Cboe's 30-day expected volatility of oil, from options on the fund USO.

## What published work says

- [Chevallier and Sévi](https://prod-mulpress.lib.mcmaster.ca/esr/article/view/552/530) (monthly, sample to 2010): the OVX level alone did not predict oil returns. OVX variance less realized variance, the "fear premium", did, and a high premium came before lower returns. They tested no trading rule and nothing out of sample.
- [Volatility-managed commodity futures portfolios](https://strathprints.strath.ac.uk/82764): cutting positions when volatility is high looked good in sample and did not help out of sample.

So rules L and F are the idea as asked, with weak published support. Rule P is the published signal.

## Rules tried: 3, at 3 frequencies, on 2 groups = 18 readings

"Typical" is the median of the past 252 trading days, today included.

| Rule | Risk-on: hold long | Risk-off |
|---|---|---|
| L | OVX at or below typical | Short |
| F | OVX at or below typical | Flat |
| P | Fear premium at or below typical | Short |

- **Fear premium:** (OVX / 100) squared, less the yearly variance of USO's past 22 daily log returns.
- **Frequencies:** decided every trading day, on Fridays, or on the last trading day of the month. An unfinished period gives no decision.
- **Groups:** oil (WTI, Brent) and energy (those two, Henry Hub gas, gasoline). Diesel and TTF have no free fund with a long history.
- **Size:** 40% / yearly volatility of the past 60 daily returns, divided by the number of markets with data, as in strategy 1. Changed when the side turns or the size is 20% out of line.
- **Trades** at the next daily candle's open, the morning after the signal.

The one-year median, the split at the median and the 22 days are my choices, made in
advance. The papers give no threshold. No other values will be tried.

## Data

- OVX, from Yahoo: every trading day from 2007-05-10, no gaps.
- Funds in place of dated futures, less Treasury bills: USO (2006), BNO (2010), UNG (2007), UGA (2008). Their rolls are in the return. **A pass is provisional until repeated on dated futures.**

## Costs

As in strategy 1: 2.4 bp fee a side, Kalshi's 90th-percentile spread, zero extra
funding in the main case, leverage at most 2x, $10,000 account, cash earns nothing.
Stressed funding is shown but does not decide, because it partly counts the curve twice.

## Order of testing

1. **Cost check, before 2024.** Price gains must be at least twice the trading costs. If not, stop.
2. **2024 and 2025.** If the net return is not above zero, stop.
3. **2026**, opened once, for the readings still alive.
4. **Kalshi window, information only.** After the verdicts, all nine rule and frequency pairs run on WTI on Kalshi's own quotes and funding since 2026-10-14, next to USO over the same days. It decides nothing. It shows whether costs and funding are modeled fairly.

## Pass mark, all required

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the yearly mean return for 2024-2026 is above zero (whole weeks resampled).
3. **Allowing for 18 tries:** the chance that the best of 18 rules with no edge does this well is below 5%, for 2024-2026.
4. Net return for 2024-2026 still above zero at 1.5 times the costs.
5. Still above zero with any one market left out, and with the best month removed.

Comparisons shown, not part of the pass mark: long all the time at the same risk, and
the same sequence of sides started at a random date (200 draws).

## Known limits, stated in advance

- Three years is short. A fail means "not shown to work". The build period, about 15 years, is the better guide to whether any edge exists, and most of it is after the paper's sample.
- I already knew that the trend rule lost 34% in energy in 2024-2025, and that OVX passed 120 in 2026. No return of an OVX rule was computed on any period.
- OVX describes oil. Its use for gas and gasoline is an assumption.
- The month of the April 2020 crash, with OVX at 325, can dominate a full-period result.
