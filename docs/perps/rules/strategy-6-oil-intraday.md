# Strategy 6, oil intraday momentum. Frozen rule

Written and committed on 2026-12-26, before any intraday oil price was bought for it.
If a rule here and the code disagree, the run does not count.

## What published work says

Wen, Indriawan, Lien and Xu, [Intraday Return Predictability in the Crude Oil Market](https://journals.sagepub.com/doi/abs/10.5547/01956574.44.4.zwen)
(Energy Journal, 2023). On inventory report days, the third half hour (from 10:30 AM ET) predicts the
last half hour in the same direction. On other days the first half hour does, mostly through its overnight part.

I could read only the abstract. It does not give the years or the clock times of the first and last
half hours. If 10:30 starts the third, the day starts at 9:30, which is stock exchange hours, so I take
the last half hour as 3:30 to 4:00 PM. That is my inference.

## Rules: 2 readings, WTI only

1. **W, report days:** Wednesdays. Side = sign of the 10:30 to 11:00 AM return.
2. **O, other days:** Monday, Tuesday, Thursday, Friday. Side = sign of the return from 4:00 PM the
   trading day before to 10:00 AM, so the overnight part is included.
3. **Both:** enter at the first quote from 3:30 PM ET, leave at the first from 4:00 PM. No trade if the
   signal is exactly zero, or a quote is missing for 5 minutes. Weeks with a US federal holiday from
   Monday to Wednesday are skipped, because the report moves.
4. **Contract:** the first WTI future with at least 10 trading days left; the signal uses the same one.
5. **Size:** 1x the account, $10,000.

## Costs and the check

CME best bid and offer each minute, from Databento. Fee 2.4 bp a side plus Kalshi's 3.7 bp spread
(90th percentile): **8.5 bp** a round trip.

**Cost check, 2010 to 2023:** the average gain before costs must be at least 17 bp. A reading that
misses it fails, and 2024 to 2026 stays closed. As Alfredo's brief says, this is the only step at first.

If one passes, it goes on with strategy 4's order and pass mark: 2024-2025, then 2026 once.
Comparisons shown: always long, random sides. No other window, day or filter will be tried.
