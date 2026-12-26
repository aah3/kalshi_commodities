# Gold overnight against daytime. Frozen rule

Written and committed on 2026-12-26, before any strategy result was seen. Code:
`perps/overnight.py` (rule and prices) and `perps/strategy_overnight.py` (test). If a rule here
and the code disagree, the run does not count.

The idea, as Alfredo approved it: hold gold only during the hours that have historically done better.

## What published work says

- [Blose and Gondhalekar (2014)](https://econpapers.repec.org/RePEc:taf:apeclt:v:21:y:2014:i:18:p:1269-1272), 1985 to 2012: gold futures rose overnight and fell in the day. The GLD fund also did better overnight. The gap had been shrinking.
- [Blose, Gondhalekar and Kort (2018)](https://link.springer.com/10.1007/s12197-017-9403-0) finds the same across gold-related assets.
- [A 2019 thesis](https://research.cbs.dk/en/studentProjects/gold-price-dynamics-around-the-clock/), 2001 to 2018: gold rises in Asian hours and falls in the rest. Costs left its strategies behind simply holding.

I read abstracts and parts of these, not the full papers. 2013 onward is after the 2014 paper's sample and counts most.

## Rules tried: 2

Overnight is 4:00 PM ET to 9:30 AM ET on the next US trading day, so it includes weekends.
Daytime is 9:30 AM to 4:00 PM ET. These are GLD's trading hours. Same size as the account, no
leverage, no signal and no filter.

- **N, overnight only, the idea as asked.** Long gold overnight, nothing in the day.
- **B, both halves, as published.** Long overnight, short in the day.

No other hours will be tried.

## Data

GLD's opening and closing prices from Yahoo, from 2004-11-18. **A pass is provisional until repeated on futures or Kalshi prices.**

The main case uses GLD's plain price change. Kalshi's perp follows the spot price, and its cost of
carry is charged through funding, not through the price. Earlier strategies took Treasury bill
interest off fund returns. That version is also shown; it is the harsher one for a rule that is long at night.

## Costs

Taker fee 0.72 bp a side and Kalshi's 90th-percentile spread, 1.96 bp: 3.4 bp for a round trip. N
makes one round trip a day and B makes two, about 9% and 17% of the account a year.

**Funding is paid at 10:00 AM ET every day, weekends included.** N skips it on trading days but pays it on
Saturdays, Sundays and holidays. B is short at 10:00 AM on trading days, so it is paid when funding is positive. The main case uses zero
funding. In the stressed case, whoever holds at each payment pays a bad day's rate.

## Order of testing

1. **Cost check, before 2024.** The average price gain per day traded must be at least twice that day's trading costs: 6.8 bp for N, 13.6 bp for B. If not, stop.
2. **2024 and 2025.** If the net return is not above zero, stop.
3. **2026**, opened once, for the rules still alive.
4. **Kalshi window, information only.** After the verdicts, both rules on Kalshi's own minute quotes and funding since 2026-09-11, next to GLD on the same days. It decides nothing.

## Pass mark, all required

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the yearly mean return for 2024-2026 is above zero (whole weeks resampled).
3. Allowing for 2 tries, the chance that the best of 2 rules with no edge does this well is below 5%, for 2024-2026.
4. Net return for 2024-2026 still above zero at 1.5 times the costs.
5. Still above zero without the best month. There is one market, so leaving one out is not possible.

Comparisons shown, not part of the pass mark: doing nothing (zero), holding gold all the time, and N
or B with a coin flip for direction each day (200 draws).

## Known limits, stated in advance

- Yahoo's opening price is GLD's first trade. A real order may do slightly worse.
- I am not blind here. While reading I saw a web article putting GLD's overnight gain near 4 bp a night. That is below the 6.8 bp needed, so I expect N to stop at the cost check.
- Gold rose strongly in 2024 and 2025, so any rule that is long will look good there. Beating "hold gold" matters.
- Resting orders would cost less than 3.4 bp, but they fill only sometimes and mostly at bad moments. They are not tested here.
