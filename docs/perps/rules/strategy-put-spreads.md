# Selling put spreads on SPY, QQQ and IWM, 1 to 8 weeks to expiry. Frozen rule

Written and committed 2026-12-29, before any result of these rules was seen. Alfredo's request: limited downside, limit orders, held to expiry, closed if assigned, several expiries, results grouped by volatility at the time of the trade.
Code: `perps/strategy_put_spreads.py`, with `perps/options.py`. If a rule here and the code disagree, the run does not count.
Same quotes as the three tests before, April 2013 to December 2023. **Not fresh:** 18 readings came before, so 25 tries count. Cannot be traded on Kalshi.

## Rule

- **Sell** the put nearest 0.25 delta and **buy** the put nearest 0.10 delta (within 0.05), same expiry, on the last trading day of each week at 3:45 PM ET.
- **Expiry:** exactly 1, 2, 3, 4, 5, 6 or 8 weeks later, on a last trading day of a week. One to six weeks can be sold nearly every week, eight weeks about once a month. Eight weeks stands for "and longer"; seven is skipped.
- **Hold to expiry.** No stop, no hedge.
- **At expiry**, by the ETF's official close: above the sold strike both puts lapse. Below the bought strike both are exercised and the loss is the full width. In between the sold put is assigned: the shares are taken at its strike and sold at the next trading day's open.
- **Size:** the most that all open spreads can lose together is 25% of the account, a third in each ETF, spread over the weeks an expiry stays open (N weeks: 1/N of it each week; eight weeks: half at each sale).

## Fills and costs

- **Limit order, the judged case:** filled at the middle of bid and ask, every time. This is Alfredo's assumption. The quotes cannot show whether such an order fills. In the silver test on Kalshi resting orders filled more often on losing trades.
- **Halfway** between the middle and the far side, and **crossing** (sell at the bid, buy at the ask), to show how much hangs on the fill.
- Always $0.68 a contract for each leg at entry, nothing for lapsing, exercise or assignment, and 1 cent a share to sell assigned shares.
- A sale is skipped if a leg has no bid or the sold leg's bid is under half its ask.

## Readings: 7

One for each expiry, all three ETFs together, limit-order fill.

## Pass mark, all required

A put spread gains when shares rise, so as in the last test it must beat holding SPY, QQQ and IWM in equal parts at the same weekly volatility (the size is worked out afterwards). The **gap** is the difference in weekly return.

1. The chance that the best of 25 tries has a gap this good with no edge is under 5% (whole weeks resampled).
2. Gap above zero in both halves, before and after the middle of August 2018, at the halfway fill, and without its best quarter.
3. Net result above zero.
4. Worst fall no deeper than that of the same-risk holding.

A reading that passes earns a check on 2024 to 2026 (not approved for purchase) and on real fills. The others stop here.

## By volatility at the time of the trade: shown, not judged

- Each ETF's own index (VIX, VXN, RVX) at the close before the trade, sorted over all weeks into fifths from calm to stormy. The cut points use the whole period, so this looks back; it is not a rule that could have been traded.
- For each fifth and expiry: the average result as a share of the most the spread could lose, how often it won, how often it had to win to break even, and what the ETF did meanwhile.
- 95% ranges resample whole calendar quarters, because spreads sold in neighboring weeks overlap.
- 35 cells are shown, so one or two will look special by luck alone.

## Known in advance

- Hedged single puts at these deltas made a little on these quotes, at the middle price most.
- Selling at-the-money puts trailed the same-risk holding even before costs.
- Early assignment before expiry, margin and taxes are ignored. Shares can still move after the close on expiry day, which is ignored too.
- Valued once a week.
- No other delta, width, expiry or size will be tried to rescue a result.
