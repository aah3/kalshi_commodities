# Options by volatility regime: put spreads, bought puts and bought calls. Frozen rule

Written and committed 2026-12-30, before any profit or loss of these rules was seen; the regimes themselves were looked at. Alfredo's idea: keep the put spread, buy puts when volatility is in a high regime and calls when it is in a low one, so as to take part in rallies and limit falls. Alfredo also asked for combinations and for other ideas of the same kind.
Code: `perps/strategy_vol_regimes.py` and `perps/vol_regime.py`. If a rule here and the code disagree, the run does not count.
SPY, QQQ and IWM, April 2013 to December 2023, on the quotes already owned. **Not fresh:** 26 option readings came before. Cannot be traded on Kalshi.

## Regimes

- A two-state Markov switching model of the log level of each ETF's own index (VIX, VXN, RVX). Each state has its own average and spread; the one with the higher average is **high (1)**, the other **low (0)**.
- Refitted on the last trading day of each year on the past 2,000 trading days, used the next year. The chance of the high state on a day uses that day and earlier ones only.
- **High when the chance is above 50%** at the close before the trade.

## Trades

- Every last trading day of a week, 3:45 PM ET, one third of the account for each ETF, 1/N of it each week for N-week options, so a full book has **one option of each kind for every ETF share the account could buy**.
- Strikes by delta (within 0.05). Expiry 2, 4 or 6 weeks. Held to expiry unless said.
- **At expiry every option is closed at its worth at the ETF's official close**, with 1 cent a share if it is worth something. This differs from the put spread test, where assigned shares were held to the next open: that left the loss uncapped over a weekend.
- Legs that cancel are not traded.

| | Low volatility | High volatility |
|---|---|---|
| 1. Put spread, always | sell put spread | sell put spread |
| 2. Regime options | buy call | buy put |
| 3. Put spread plus regime options | sell put spread, buy call | sell put spread, buy put |
| 4. As 3, closed when the regime changes | same | same |
| 5. Own volatility when low, sell when high | buy call | sell put spread |
| 6. Pay for the call, cheapen the put | sell put spread, buy call | buy put spread |
| 7. Shares, insured when high | hold ETF | hold ETF, buy put |

- Put spreads sell 0.25 and buy 0.10 delta. Bought puts and calls are 0.30 delta. The put spread bought in 6 sells 0.10 delta against the 0.30 put.
- In 4, on a weekly date with a changed regime the ETF's open packages are closed at that day's quotes.
- 7 holds the ETFs at 1x all the time, reset weekly at 1 cent a share.

**Combinations:** each of 2 to 7 with bought deltas 0.20, 0.30 and 0.40 and 2, 4 and 6 weeks (9 each); the put spread with 0.25/0.10, 0.30/0.15, 0.40/0.20 and 0.40/0.10 and the same expiries (12). 66 in all, so with the earlier 26, **92 tries count**. The main case of each is 4 weeks with the deltas in the list above. All combinations are shown.

## Costs

Shown before all costs, with limit orders filled at the middle plus fees, and crossing the spread. $0.68 a contract for each option at entry and when closed early. **The limit order case is judged**, as Alfredo assumed in the last test, and must survive halfway to the far side.

## Pass mark for the seven main cases, all required

1. **More than shares:** the return beyond the ETFs' own moves (slope from weekly returns) has a chance under 5% of being this good with no edge, over 92 tries.
2. That return is above zero in both halves, before and after the middle of August 2018, at the halfway fill, and without its best quarter.
3. A higher Sharpe than holding the ETFs, and a worst fall no deeper than the ETFs at the same weekly volatility.

One that passes earns a check on all weeks of 2024 to 2026, which need a purchase Alfredo has not approved. The others stop here.

Shown, not judged: bought calls and puts in each regime, on their own, to see if the regime picks the right one; each ETF alone; holding the ETFs only in the low regime.

## Known in advance

- Buying options has paid the seller on average in these years, so 2 starts behind.
- The high state is common after 2020: 2021 and 2022 are almost all high.
- The account is valued once a week. Early assignment, margin and taxes are ignored.
