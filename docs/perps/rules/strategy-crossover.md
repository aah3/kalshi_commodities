# Moving average crossover with RSI. Frozen rule

Written and committed on 2026-12-27, before any strategy result was seen. Code: `perps/crossover.py`
(signals) and `perps/strategy_crossover.py` (test). If a rule here and the code disagree, the run does not count.

## Question

Alfredo asked for the momentum strategy commodity traders describe: go long or short when a short moving average crosses a medium one, and
let the position run until the opposite signal. The traders say the key is the starting point and not getting in too late. Does RSI(14) add anything to that?

No earlier test here used a moving average crossover or RSI. Strategy 1 used the sign of 1, 3 and 12 month returns and price breakouts.

## What published work says

- [Szakmary, Shen and Sharma (2010)](https://ideas.repec.org/a/eee/jbfina/v34y2010i2p409-426.html): crossovers made money after costs in at least 22 of 28 commodity futures over 48 years.
- [Park and Irwin (2005)](https://ageconsearch.umn.edu/record/14771/files/rr050004.pdf): twelve trend systems, crossovers included, on 12 futures markets. +4.1% a year in 1978-1984, -5.8% in 1985-2003.
- [A test of 7,846 rules on crude oil from 2006](https://ideas.repec.org/a/taf/eurjfi/v25y2019i17p1793-1815.html): strong in sample, nothing that lasted.

So the evidence is mixed, and older results look better than newer ones.

## Rules tried: 4, on 3 groups, giving 12 readings

**M. Crossover alone (baseline).** Simple averages of the last 20 and 50 daily closes. Long after the 20 crosses above the 50, short after it crosses
below. The first position waits for a first crossing. Each crossing closes one position and opens the other, so it is always in the market.

The other three change **only when a position opens**. A crossing always closes the old one. If RSI does not allow the new one yet, the account waits
in cash, and enters on the first day it does. RSI is Wilder's, 14 days. Levels are given for longs and mirrored for shorts.

| Rule | Opens a long when | Idea |
|---|---|---|
| C. RSI agrees | RSI is above 50 | The move still has strength |
| L. RSI not stretched | RSI is below 70 | Do not chase a move that has already run |
| P. RSI pullback | RSI is below 50 | Wait for a dip in the new trend for a better starting point |

| Group | Markets |
|---|---|
| All ten | the two below together |
| Energy | WTI, Brent, Henry Hub gas, gasoline, diesel |
| Metals | gold, silver, platinum, palladium, copper |

20 and 50 are the common "short and medium" pair and 50 and 70 the standard RSI levels. They are choices, made in advance.

**Size:** 40% / yearly volatility of the past 60 days, divided by the number of markets in the group with enough history. Set when a position opens and left alone. At most 2x in all. No stop and no profit target.

**Timing:** decided on a day's close, traded the next trading day: at the settlement for futures, at the open for funds.

## Data and costs

- Energy: dated futures from Databento, July 2010 to 24 December 2026, each month's contract held and rolled as in strategy 3. Averages and RSI read the chained return of what is held, so a roll is not mistaken for a move.
- Metals: funds less Treasury bills. GLD from 2004, SLV from 2006, PPLT and PALL from 2010. CPER from 2019: before that it often did not trade for days and some closes are plainly wrong.
- TTF gas and aluminium are also on Kalshi but have no usable history here. Crypto is left out, since the question is about commodities.
- Lowest-tier taker fee a side, 2.4 bp in energy and 0.72 in metals, plus Kalshi's 90th-percentile spread. Rolls pay both legs. $10,000 account, Kalshi's maintenance margin, cash earns nothing.

## Order of testing

1. **Cost check, before 2024.** Price gains at least twice the trading costs. If not, stop.
2. **2024 and 2025.** If the net return is not above zero, stop.
3. **2026**, opened once, for readings still alive.

If any rule of a group goes on, rule M is run next to it for comparison even if it has failed. That cannot revive it.

## Pass mark, all required

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the yearly mean return for 2024-2026 is above zero (whole weeks resampled).
3. The chance that the best of 12 rules with no edge does this well is below 5%, for 2024-2026.
4. Net return for 2024-2026 above zero at 1.5 times the costs, without the best month, and with any one market left out.

**RSI adds value** only if the 95% range of its Sharpe ratio less the baseline's, on the same weeks, is above zero. With nine such comparisons, one that barely clears is weak evidence.

Shown, not part of the mark: before costs, stressed funding, always long at the same risk, and the same trades with random direction (200 draws).

## Information only, before 2024

These decide nothing, and none of them may replace the rule above afterwards.

- Each market alone, for all four rules.
- Other averages for rule M: 5/20, 10/30, 10/50, 20/100, 50/100, 50/200.
- Rule M entered 5, 10 and 20 trading days after the crossing, to measure what being late costs.

## Known limits, stated in advance

- **2024-2026 is not clean for trend.** Strategy 1 was opened there: its trend rule lost 34% in energy in 2024-2025, and made 41% on eight markets with crypto in 2024-2026. A crossover follows much the same moves. A pass would be a lead that needs data after 24 December 2026, not proof.
- I know the broad history: the oil falls of 2014 and 2020, gas in 2021-2022, and the gold and silver rise of 2025. No return of any rule here was computed. I did count, before 2024, how often RSI holds an entry back: about 1 crossing in 6 for C, 1 in 11 for L and 5 in 6 for P. So C and L can differ little from M.
- Energy trades one full day after the signal, which is slower than a trader at a screen.
- Funds trade only in US hours and carry yearly costs of 0.4% to 1%.
- Kalshi funding is assumed to equal the futures curve, which one month of data did not support.
- **No other average, RSI level, exit or market will be tried.**
