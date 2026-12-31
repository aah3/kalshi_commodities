# Sell one at-the-money call, buy two higher calls, on SPY. Frozen rule

Written and committed 2026-12-30 ET, before any result was seen. Asked for by Alfredo after [covered calls](strategy-covered-calls.md) lost to SPY. Traders call it a call ratio backspread.
Code: `perps/strategy_call_backspread.py`. If a rule here and the code disagree, the run does not count. Cannot be traded on Kalshi.

**Question.** Can this make money consistently, and do simple exits control its losses?

**How it pays.** If SPY falls, all calls lapse and the small amount taken in or paid is the result. If SPY rises a lot, two calls gain against one. The loss is in between: it is largest when SPY ends exactly at the higher strike, where the sold call costs the full gap and the bought calls are worth nothing.

**Already known.** These quotes were used for covered calls. There, calls sold at 0.50 and 0.30 delta for 4 weeks both did about 1.5% a year worse than their share exposure to 2023, and about 0.7% better after. That suggests this trade gained a little before 2024 and lost a little after. So the result is partly foreseeable, and 2024 to 2026 is not fresh.

## Trade

- **Sell** one call nearest 0.50 delta. **Buy** two calls at 0.35, 0.30 or 0.20 delta, same expiry. At 0.30 the two cost about what the one brings in.
- **Maturity:** 2, 4, 8 or 13 weeks, chosen as for covered calls.
- **Exits:**
  - *Hold* to expiry.
  - *Half-way:* close all three after half the weeks (1, 2, 4 or 6) and open a new set. Most of the time decay that causes the loss in the middle comes late.
  - *Half-way, calm only:* the same, but open only when VIX closed the day before below its median of the past year, when options are cheap.
- **36 combinations.** All start weeks are run and averaged.
- **Size:** one set for every 100 shares' worth of SPY in the account, with no shares held. Results are above Treasury bills.
- **Costs:** sell at the bid, buy at the ask, $0.68 a contract each way, $0.02 a share for calls settled in shares. Early closing crosses the quoted spread of each call. Before costs: middle prices and no fees.
- **Early exercise** before dividends as for covered calls, for the sold and the bought calls.

## How it is judged

Four headline versions, all buying 0.30 delta: 4 weeks held, 13 weeks held, 13 weeks half-way, 13 weeks half-way in calm only.

2013 to 2023, all required:

1. The return beyond SPY's own moves has a chance under 5% of being this good with no edge, over 247 tries (211 before, 36 here).
2. That return is above zero in both halves (split August 15, 2018) and without its best quarter.
3. The trade made money after costs.

2024 to December 24, 2026, one run: **confirmed** if it made money and that return is above zero with its whole 95% range; **dropped** if it lost money or that return is zero or below; **open** otherwise. A version needs both periods.

Shown, not judged: results by how far SPY moved over the trade, share of trades won, worst trades, by year, and the trade added to 100 shares of SPY.

## Known in advance

- Values are weekly. An exit cannot react inside a week.
- Ranges of the kind "wins rarely, wins big" need long samples. Under three years after 2023 is short.
- A broker asks for margin of about the gap between the strikes. Taxes are ignored.
