# Calls when volatility falls, put spreads sold when it rises: sizing, and a check on 2024 to 2026. Frozen rule

Written and committed 2026-12-30, before any result of the sizing was seen and before the missing quotes were bought ($4.74 by Databento's quote; the purchase waits for Alfredo's yes).
Alfredo asked to take this mix of the [test before](strategy-vol-direction.md) further, and for a version that sizes by regime: 80% when volatility is high, 120% when risk is on. It was the best of the options-only mixes on 2013 to 2023, chosen after 169 tries, so its result there proves little.
Code: `perps/check_vol_direction.py`. If a rule here and the code disagree, the run does not count.

## The two versions, nothing else

- **Plain**, unchanged: SPY, QQQ and IWM, every last trading day of a week. If the ETF's index is in the **falling** state (10-day changes, chance of rising at most 50%), buy the 0.30-delta call; if **rising**, sell the 0.25-delta put and buy the 0.10-delta put. 4 weeks, held to expiry, settled at the official close. One option per ETF share the account could buy, a quarter each week.
- **Sized by regime:** the same trades at **120% of that size when falling and 80% when rising**. The size is set at entry; open positions are left alone. "High volatility" is read as the rising state, since that is the regime this mix uses.

Limit orders filled at the middle plus fees are judged, and halfway and crossing are shown, as before.

## 2013 to 2023: sizing only

One more try (170). Shown next to the plain version, and next to ETFs held at 120% and 80% by the same regime. No verdict can come from these years.

## 2024 to 2026: the check

Entries from January 5, 2024, expiries up to December 24, 2026. Regimes keep being refitted each year end on past days only. Each version gets one verdict:

- **Confirmed** if all hold: it made money; its return beyond the ETFs' own moves is above zero with its whole 95% range, at the halfway fill, and without its best quarter; its Sharpe beats the ETFs'; its worst fall is no deeper than the ETFs at the same weekly volatility.
- **Dropped** if it lost money, or the return beyond the ETFs' moves is zero or below.
- **Open** otherwise. Nothing more is tried or bought then without Alfredo's yes.

**Does sizing help?** Yes only if the sized version has the higher Sharpe on both 2013 to 2023 and 2024 to 2026. Scaling the size up alone does not count as help.

## Known in advance

- Three years are short. On 2013 to 2023 the return beyond the ETFs was -0.04% a year with a range of 1.4 points each way, so "confirmed" is unlikely even if a small edge exists.
- Put spreads sold in the high-volatility weeks of 2024 to 2026 were already looked at (made money, less than shares with the same exposure), and the ETFs rose over these years. How often the new regimes are rising was looked at: 19% of days for VIX, 28% VXN, 17% RVX.
