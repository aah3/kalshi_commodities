# Gasoline against crude by season. Frozen rule

Written and committed on 2026-12-26, before any strategy result was seen. Code:
`perps/gasoline.py` (signals) and `perps/strategy_gasoline.py` (test). If a rule here and
the code disagree, the run does not count.

The idea: hold gasoline and short oil ahead of the driving season, then reverse later in
the year. Every position is a pair, so a rise in both prices alike earns nothing.

## What published work says

The sources disagree about which months matter, which is a warning in itself.

- [Teetor, Finding Seasonal Spreads](http://quantdevel.com/html/findingSeasonalSpreads.html) (February 2009, data from 1997): crude beat gasoline in May and June, gasoline beat crude in November and December. Other months were unclear. No trading test, no costs.
- [Seasonal pair trading](https://www.r-bloggers.com/2011/01/seasonal-pair-trading/) (data 1997 to 2010): could not repeat Teetor's result in full. Gasoline did better in March, crude in June and September.
- [NexusFi](https://nexusfi.com/a/instruments/rbob-gasoline-rb-futures): traders buy the spread in January or February and hold through April. No statistics.
- [EIA](https://eia.gov/todayinenergy/detail.php?id=60862): the margin drops after summer with the switch to winter-grade gasoline. This describes prices, not returns, and futures may already include it.
- [A 1999 conference paper](https://ageconsearch.umn.edu/record/285759/files/confp14-99.pdf) (1985 to 1998): buying the gasoline margin at its seasonal low and selling at its high was not reliably profitable after costs.
- [Keloharju, Linnainmaa and Nyberg, Return Seasonalities](https://www.nber.org/papers/w20815.pdf): assets tend to repeat their past returns in the same calendar month.

## Rules tried: 3

"Long" is long gasoline and short WTI in equal dollars. "Short" is the reverse.

| Rule | Long | Short | Flat |
|---|---|---|---|
| D, driving season (the idea as asked) | February, March, April | September, October | Other months |
| T, Teetor's months | November, December | May, June | Other months |
| S, same month in past years | Pair's average return in that calendar month, over all earlier years, is above zero | Average is below zero | Fewer than 5 earlier years |

- **Decided** on the last trading day of the month for the month ahead. Trades at the next daily candle's open.
- **Size:** each leg is 20% / yearly volatility of the pair's past 60 daily returns (gasoline's return less WTI's), at most 1x the account a leg, so 2x in all. Reset each month.
- **Start:** D and S as soon as the data allow. T from March 2009, after it was published, so all of its results are out of sample.

The months of D, the 20%, the equal dollars and the five years are my choices, made in advance
from the sources above. September and October are used, not November, because Teetor found
gasoline strong in November. No other months will be tried.

## Data

Funds in place of dated futures, less Treasury bills: UGA for gasoline (from February 2008)
and USO for WTI. Their rolls are in the return. **A pass is provisional until repeated on
dated futures.** Yahoo's continuous gasoline price is not used: its jump from summer-grade
to winter-grade contracts would look like a seasonal profit nobody could earn.

## Costs

As in strategy 1: 2.4 bp fee a side, Kalshi's 90th-percentile spread (9.7 bp gasoline, 3.7 bp
WTI), zero extra funding in the main case, $10,000 account, cash earns nothing. One round trip
in the pair costs about 23 bp of one leg. Stressed funding is shown but does not decide.

## Order of testing

1. **Cost check, before 2024.** Price gains must be at least twice the trading costs. If not, stop.
2. **2024 and 2025.** If the net return is not above zero, stop.
3. **2026**, opened once, for the rules still alive.

## Pass mark, all required

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the yearly mean return for 2024-2026 is above zero (whole weeks resampled).
3. Allowing for 3 tries: the chance that the best of 3 rules with no edge does this well is below 5%, for 2024-2026.
4. Net return for 2024-2026 still above zero at 1.5 times the costs.
5. Still above zero with Brent (BNO) in place of WTI, and with the best month removed.

Comparisons shown, not part of the pass mark: long gasoline against crude all the time at the
same size, and the same calendar shifted by 1 to 11 months. If the season matters, the
real calendar should beat nearly all of its 11 shifted copies.

## Known limits, stated in advance

- One season a year. Three years hold only three springs, so item 2 is hard to meet even for a real edge. A fail means "not shown to work". The build period is the better guide.
- I know the general history of gasoline margins, such as the 2022 spike. No return of any of these rules was computed on any period. UGA was one of four funds in the volatility test, which used 2024-2025.
- Kalshi's gasoline perp has existed since 2026-12-10, so its funding across the seasons is unknown. December 2026 showed energy funding does not match the futures curve.
- The best gasoline quote on Kalshi was about $700 deep in the Stage 1 books. $10,000 a leg would not fill at the quoted spread.
