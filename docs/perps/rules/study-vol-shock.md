# Do prices rebound after a volatility spike? Design, fixed before any result

A measurement, not a trading strategy. Alfredo's question of 2026-12-29: when a price falls and
its volatility index jumps, how fast does each go back, and does high volatility today mean
higher returns later? Only the number of shocks was looked at before this was written.

Code: `perps/vol_shock.py` and `perps/study_vol_shock.py`.

## Pairs

| Market | Prices (above Treasury bills) | Volatility index | From | Kalshi perp |
|---|---|---|---|---|
| S&P 500 | SPY | VIX | 1993 | KXUS500PERP |
| Nasdaq-100 | QQQ | VXN | 2001 | KXUSTECH100PERP |
| Russell 2000 | IWM | RVX (FRED) | 2004 | KXUS2000PERP |
| WTI | USO | OVX | 2007 | KXWTIFUTURE |
| Brent | BNO | OVX | 2010 | KXBRENTFUTURE |
| Gold | GLD | GVZ | 2008 | KXGOLDPERP |
| Silver | SLV | VXSLV (FRED to 2022-02, then Yahoo) | 2011 | KXSILVERPERP |

Everything stops at the end of **2023**. 2024 to 2026 stays unopened, so a strategy built on this
can still be tested fairly. (For OVX rules 2024-2025 is already used.) WTI and Brent after shocks are repeated on dated futures.

## Shock

A day on which the price falls 1.5 standard deviations or more **and** the volatility index rises
1.5 or more, each against its own previous 60 days, with no other such day in the previous 10
trading days. That gives 181 shocks in the S&P, 80 in WTI, 50 in gold.

- **Quiet fall**, for comparison: the same fall without the volatility jump.
- **Calmed**: the first close within 21 days at which volatility has given back a third of its rise. This is the "wait until volatility turns" entry.

## Questions

1. **Volatility.** Share of the jump undone after 1 to 63 days, and the days until it is back at its level before the shock.
2. **Price.** Return over the next 1, 5, 21 and 63 days, from the shock and from "calmed", next to the average day. Days until the loss is made good, next to an ordinary day's wait for a gain of the same size relative to expected volatility.
3. **Leading indicator.** Rank correlation of three readings with the return over the next 5, 21 and 63 days: **level** (index against its past-year median), **change** (over 5 days) and **premium** (index against the past 22 days' actual volatility).

Returns in question 3 and in the luck test are divided by the move the index itself expected. Otherwise a few wild
months decide everything, and more return for more risk would look like an edge.

## Luck

The whole run of shocks or readings is slid against the returns by a random number of days, at least 252, the same for
every market, 2,000 times. That keeps the clustering and the links between markets.
Markets are averaged into three groups: shares, oil and metals. Groups decide, single markets are only shown.
With 17 numbers in each of 3 groups, each is compared with the most extreme of all **51**.

- **Lead worth a strategy:** that chance is under 5%, both halves of the history have the same sign, and for shocks the average return is at least twice the cost of a round trip.
- **Hint:** under 5% on its own, same sign in both halves. With 51 numbers, two or three such are expected from luck.

## Known limits, stated in advance

- 1.5 deviations, 10 days and a third are my choices. No others will be tried here.
- Kalshi lists no volatility perp, so a fall in volatility cannot itself be traded there.
- Volatility jumps are picked for being large, so some falling back is certain. It says nothing about price.
- VIX and VXN close 15 minutes after the shares. Returns from the next morning's open are shown as a check.
- Shares rose over these years, so every return is set against the average day.
- Earlier work here: S&P falls of 3% (24 cases) and OVX regimes, neither tradable. I know the outline of 2008 and 2020.
- Published: [Giot](https://econpapers.repec.org/RePEc:cor:louvco:2002050) found positive short-term returns after very high VIX and VXN. [Bollerslev and Zhou](https://www.federalreserve.gov/pubs/feds/2007/200711/index.html) found that the premium of expected over actual variance predicts quarterly share returns. [Chevallier and Sévi](https://prod-mulpress.lib.mcmaster.ca/esr/article/view/552/530) found the opposite sign in oil.
