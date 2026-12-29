# Put spreads sold only when volatility is high: check on 2024 to 2026. Frozen rule

Written and committed 2026-12-29, before the quotes were bought. Alfredo approved one purchase of at most $2, for the high-volatility weeks only.
The lead comes from the [put spread test](strategy-put-spreads.md) on 2013 to 2023: spreads sold in the stormiest fifth of weeks made 10% to 12% of the money at risk at 4 to 6 weeks, more than half of it from the ETFs rebounding.
Code: `perps/check_put_spreads.py`. If a rule here and the code disagree, the run does not count.

## The one rule

- On the last trading day of a week, 3:45 PM ET, sell a put spread on an ETF **only if its volatility index closed the day before at or above the 2013 to 2023 cut**: SPY with VIX at 22.33, QQQ with VXN at 27.04, IWM with RVX at 27.55. The cuts are not moved.
- Sell the put nearest 0.25 delta, buy the put nearest 0.10 delta (within 0.05).
- **4, 5 and 6 weeks to expiry in equal parts**, because they did best and are close to each other. They are judged together, as one reading.
- Hold to expiry; assigned shares are sold at the next open. Fees, fills and skipped sales as in the test before.
- 2024-01-05 to 2026: only spreads that expired by December 24, 2026.
- Size: at most 25% of the account at risk at once, split over ETFs, expiries and the weeks each stays open.

## Verdict

Measured per spread, as a share of the most it could lose, limit order filled at the middle. **Beyond shares** is the result less that of shares with the same exposure at the start of the trade, held to the same day. Ranges resample whole calendar quarters.

- **Confirmed** if all hold: the average result is above zero, beyond shares is above zero with its whole 95% range, beyond shares is above zero at the halfway fill, and it stays above zero without its best quarter.
- **Dropped** if the average result or the average beyond shares is zero or below.
- **Open** otherwise. Nothing more is bought or tried then without Alfredo's yes.

## Known in advance

- Only 22 to 26 such weeks for each ETF, in about ten spells, many shared. A real edge of the size seen before would probably not reach "confirmed" here. This check can end the idea more easily than prove it.
- VIX levels of these years were looked at to count the weeks and price the purchase. ETF prices of these years were used in other tests of this project and rose over the period; how they moved after these weeks was not looked at.
- Between sale and expiry no quotes are bought, so the weekly account value uses each option's volatility at the sale. Results at expiry do not depend on it.
- Shown, not judged: each expiry and ETF alone, and the result when crossing the spread.
