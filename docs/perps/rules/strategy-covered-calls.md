# Covered calls on SPY. Frozen rule

Written and committed 2026-12-30 ET, before any result was seen. Asked for by Alfredo: hold 100 shares of SPY, sell one call against them, and try different strikes and maturities.
Code: `perps/strategy_covered_calls.py`. If a rule here and the code disagree, the run does not count. Cannot be traded on Kalshi.

**Question.** Does selling calls add yield to a long SPY position, or only trade away gains?

**Already known.** The years are not fresh: 186 volatility tries used 2013 to 2023, and SPY's 2024 to 2026 quotes were used for other rules. On 2024 to 2026, buying 4-week 0.30-delta calls on SPY, QQQ and IWM did worse than owning the shares, which hints that selling them did better. Calls sold in daily-hedged tests made a little after costs on SPY.

## Position

- 100 shares of SPY, dividends included, and one call sold. When it ends, the next one is sold the same day.
- **Strike:** delta nearest 0.50 (at the money), 0.40, 0.30, 0.20 or 0.10 (far above the price), within 0.05. If none, wait a week.
- **Maturity:** nearest listed expiry to 1, 2, 4, 8 or 13 weeks, among those ending on the last trading day of a week (or the day after), at least half and at most one and a half times the goal.
- **25 combinations.** Held to expiry.
- **Start week:** a 4-week call can start in any of 4 weeks. Every start is run, and the average of the starts is the result, so that luck in the roll date does not decide.
- Quotes are owned: 3:45 PM ET on the last trading day of each week, April 2013 to December 24, 2026.

## Money

- **Percent results:** one call for every 100 shares, value kept in SPY. Weekly return is SPY's return above Treasury bills plus the call's gain or loss over SPY's price.
- **Dollar results:** 100 shares and one contract throughout, no reinvesting: premium taken in, paid out at expiry, and net.
- **Expiry above the strike:** the shares are called away at the strike and bought back at that close, $0.02 a share for the round trip. The money made is capped, as in real life.
- **Early exercise:** on the day before SPY goes ex-dividend, a call in the money is exercised if the dividend is worth more than what the holder gives up (the put at that strike, plus interest to expiry). We then miss the dividend and buy back at the next open. No new call until the old one would have ended.
- **Costs:** the call is sold at the bid, $0.68 a contract. Before costs: middle price and no fees.

## How it is judged

Four headline versions: 0.50 delta 4 weeks (the classic monthly at-the-money program), 0.30 delta 4 weeks, 0.30 delta 1 week, and 0.30 delta 13 weeks. The other 21 are shown.

A covered call holds less stock risk than SPY, so beating SPY outright is not required, and earning premium is not enough. Two comparisons: **SPY itself**, and **SPY sized down to the same volatility**.

2013 to 2023, all required:

1. The return beyond SPY's own moves has a chance under 5% of being this good with no edge, over 211 tries (186 before, 25 here).
2. The gain over SPY at the same volatility is above zero in both halves (split August 15, 2018) and without its best quarter.
3. The worst fall is no deeper than SPY's at the same volatility.

2024 to December 24, 2026, one run: **confirmed** if that gain is above zero with its whole 95% range; **dropped** at zero or below; **open** otherwise. A version needs both periods.

Shown, not judged: results by year, by how SPY did that week, by VIX at the sale (three equal groups, cut on 2013 to 2023), and XYLD, a real fund that sells monthly at-the-money S&P 500 calls (fees of about 0.6% a year).

## Known in advance

- Values are weekly, so falls inside a week are missed.
- SPY rose strongly in both periods, which is hard on covered calls. A flat market would suit them better.
- Taxes are ignored. Shares called away can trigger a tax bill, and premiums are often taxed as short-term gains.
