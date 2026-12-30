# Options by rising and falling volatility. Frozen rule

Written and committed 2026-12-30, before any profit or loss of these rules was seen; the regimes themselves were looked at. Alfredo's idea, after the [test on levels](strategy-vol-regimes.md) failed: volatility that is still high but coming down should count as low, so the regime should follow recent changes, not the level.
Code: `perps/strategy_vol_direction.py`, on top of `perps/strategy_vol_regimes.py` and `perps/vol_regime.py`. If a rule here and the code disagree, the run does not count.
**Not fresh:** same ETFs, years and quotes as before, after 92 tries. Everything not named here (trades, sizing, settlement, costs, valuation) is as in the test on levels.

## Regimes

- A two-state Markov switching model of the **log change of each ETF's index over the past 10 trading days**. The state with the higher average change is **rising (1)**, the other **falling (0)**.
- Both states share one spread. With a spread each, a very large fall can look most like the wide, rising state.
- Refitted each year end on the past 2,000 trading days. The chance uses that day and earlier ones only. **Rising when it is above 50%** at the close before the trade.
- Variations: 5 and 20 days. One day was looked at and left out: it only marks single days of jumps, 2% of all days.

What the regimes look like, 2013 to 2023: rising on 22% of days for VIX, 35% VXN, 34% RVX, with 159 to 219 changes. After the peak of March 16, 2020 all three turn to falling on March 26.

## Trades

| | Falling | Rising |
|---|---|---|
| 1. Regime options | buy call | buy put |
| 2. Put spread plus regime options | sell put spread, buy call | sell put spread, buy put |
| 3. As 2, closed when the regime changes | same | same |
| 4. Calls when falling, put spread sold when rising | buy call | sell put spread |
| 5. Paid-for call, cheaper put | sell put spread, buy call | buy put spread |
| 6. Shares, insured when rising | hold ETF | hold ETF, buy put |
| 7. Sell only when falling | sell put spread, buy call | buy put |

7 is new: sell volatility only while it is coming down, and own the put while it goes up.

**Combinations:** each with bought deltas 0.20, 0.30 and 0.40 and 2, 4 and 6 weeks at 10 days (63), and the main case at 5 and 20 days (14). 77 in all, so **169 tries count**. The main case is 10 days, 4 weeks, 0.30 delta.

## Pass mark for the seven main cases, all required

As before: return beyond the ETFs' own moves with a chance under 5% over 169 tries, above zero in both halves, at the halfway fill and without its best quarter; a higher Sharpe than the ETFs; a worst fall no deeper than the ETFs at the same weekly volatility.

One that passes earns a check on 2024 to 2026, which needs a purchase Alfredo has not approved. The others stop here.

Shown, not judged: each main case next to the same trades with regimes on levels; each option by regime; holding the ETFs only when volatility is falling.
