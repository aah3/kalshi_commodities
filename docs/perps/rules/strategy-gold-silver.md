# Gold against silver. Frozen rule

Written and committed on 2026-12-26, before any strategy result was seen. Code:
`perps/ratio.py` (signals) and `perps/strategy_gold_silver.py` (test). If a rule here and
the code disagree, the run does not count.

The idea, as Alfredo approved it: when the gold/silver price ratio stretches far from
normal, bet on it returning.

## What published work says

- [Gatev, Goetzmann and Rouwenhorst (2006)](https://nber.org/papers/w7032) is the standard rule for trading two prices that move together. It was tested on US shares, 1962 to 1997, not on metals. All the data used here is from after its sample.
- [Schweikert (2017 preprint)](https://karstenschweikert.github.io/qcoint/qcoint_20171121_preprint.pdf), on prices from 1971 to 2017, rejects a fixed long-run link between gold and silver. The link moves with market conditions, and the author warns against trading a constant one.

So the evidence leans against the idea before the test starts. I found no published gold and
silver rule with thresholds and results after costs.

## Rules tried: 2

Both hold equal dollars in each metal: half the account long, half short. No resizing while
a position is unchanged, no stop.

**R. Ratio stretch, the idea as asked.** Decided every trading day.

- Stretch: log(gold / silver), less its mean over the past 252 trading days, divided by its standard deviation over the same days, today included.
- At +2 or more, silver is cheap: buy silver, short gold. At -2 or less, the reverse.
- Close when the stretch reaches zero.

**G. The published pairs rule.** Six portfolios of a sixth each, a new one every month.

- Formation, 12 calendar months: set both prices to 1 at the start, and take the standard deviation of their difference.
- Trading, the next 6 months, same scaling: when the difference passes 2 of those standard deviations, buy the lower and short the higher. This can be the first day.
- Close when the two scaled prices cross, or when the 6 months end. It may open again after a cross.

The 252 days and the 2 in rule R are my choices, made in advance to match rule G. No other
values will be tried.

## Data

Funds GLD and SLV, less Treasury bills, from 2006-04-28. Gold and silver funds hold metal, so
they have no futures roll. **A pass is still provisional until repeated on Kalshi or dated futures prices.**

## Costs

Taker fee 0.72 bp a side on each metal, Kalshi's 90th-percentile spread (gold 1.96 bp, silver
3.77 bp), zero funding in the main case, $10,000 account, cash earns nothing. A full round trip
costs about 8.6 bp of one leg. Stressed funding makes both legs pay a bad day's funding every
day; it is shown and does not decide.

## Order of testing

1. **Cost check, before 2024.** Price gains must be at least twice the trading costs. If not, stop.
2. **2024 and 2025.** If the net return is not above zero, stop.
3. **2026**, opened once, for the readings still alive.
4. **Kalshi window, information only.** After the verdicts, both rules on Kalshi's own quotes and funding since 2026-09-10, next to the funds over the same days. It decides nothing.

## Pass mark, all required

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the yearly mean return for 2024-2026 is above zero (whole weeks resampled).
3. Allowing for 2 tries: the chance that the best of 2 rules with no edge does this well is below 5%, for 2024-2026.
4. Net return for 2024-2026 still above zero at 1.5 times the costs.
5. Still above zero without the best month, and without the best trade. There is only one pair, so leaving a market out is not possible.

Comparisons shown, not part of the pass mark: doing nothing (zero), holding both metals at the
same total size, always long silver and short gold, and the same trades with random direction (200 draws).

## Known limits, stated in advance

- Few trades. A stretch this large comes perhaps once or twice a year, so three years cannot prove much. A fail means "not shown to work".
- I know the broad history: the ratio spiked in March 2020 and in spring 2025 and came back both times, and silver rose very fast in late 2025. So 2024-2026 is not blind to me. No return of either rule was computed on any period.
- Silver moves more than gold, so equal dollars leave a net bet on metals: long silver gains when both rise.
- Metals data for 2024-2026 was opened before, for the trend rule on all eight markets, not for this one.
