# Strategy 4, gas on storage report day. Frozen rule

Written and committed on 2026-12-26, before any intraday gas price was bought or looked at.
If a rule here and the code disagree, the run does not count.

## What published work says

Prokopczuk, Simen and Wichmann, [The Natural Gas Announcement Day Puzzle](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3575861)
(Energy Journal, 2021), March 2003 to December 2018. Gas futures fall on the day of the weekly
EIA storage report, about half before the report and half after. Their trade is **short from 90
minutes before the report to 30 minutes after**. They report 12% a year after costs, a Sharpe
ratio of 1.76, and signs that the effect was shrinking.

I could read the abstract and a [preview](https://law-journals-books.vlex.com/vid/the-natural-gas-announcement-869034157),
not the full paper. The preview gives the direction, window, years and results above.

## Rule: 1 reading

1. **Days:** Thursdays with the report at its normal 10:30 AM ET. EIA moves it around holidays, so
   any week with a US federal holiday from Tuesday to Friday is skipped, and so is 9 January 2025
   (day of mourning, on [EIA's list](https://ir.eia.gov/ngs/schedule.html)).
2. **Side:** always short. No forecast of the report is used.
3. **Entry:** the first quote from 9:00 AM ET. **Exit:** the first quote from 11:00 AM ET.
   If either is missing for 5 minutes, the day is skipped.
4. **Contract:** the first Henry Hub future with at least 10 trading days left, as in strategy 3.
5. **Size:** 1x the account, $10,000. No funding falls inside the window.

## Data and costs

CME best bid and offer each minute, from Databento, 2010 to 2026. Prices are the middle of that
quote, and every fill is then made worse by Kalshi's costs: 2.4 bp fee a side and half of its
11.4 bp spread (90th percentile, all hours). A round trip costs **16.2 bp**. Kalshi's spread is
probably wider around the report, so this flatters the rule.

## Order of testing

1. **Cost check, 2019 to 2023**, all after the paper's data. The average gain before costs must be
   at least 32.4 bp, twice the round trip. If not, it fails and later years stay closed.
2. **2024 and 2025.** 3. **2026**, opened once.

2010 to 2018 overlaps the paper. It is shown to see whether I can reproduce the effect, and decides nothing.

## Pass mark, all required

1. The cost check.
2. Positive after costs in 2024-2025 and in 2026.
3. The 95% range of the average net result above zero over both together, whole weeks resampled.
4. Still positive at 1.5 times the costs, and without the best month.

Comparisons shown: doing nothing, always long in the same window, random sides (10,000 draws).
No other window, day, side or filter will be tried.
