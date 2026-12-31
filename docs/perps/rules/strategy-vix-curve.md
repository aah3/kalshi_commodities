# Trading the VIX futures curve. Frozen rule

Written and committed 2026-12-30, before any profit or loss of these rules was seen. Claude's suggestion, approved by Alfredo. Data checks before it looked at how often the curve is inverted (8% of days) and at VIXY's largest single-day moves.
Code: `perps/vix_curve.py`. If a rule here and the code disagree, the run does not count. Cannot be traded on Kalshi.

**Idea.** VIX futures usually cost more than VIX and lose value as they near expiry. Sellers collect that. In stress the curve inverts and sellers get hurt. So the shape of the curve decides when to sell, not the level or the recent path of VIX.

**Known before:** an index that is always short VIX futures made 17.7% a year from 2005 with a worst fall of 92% ([measured earlier](study-vol-selling.md)). Published rules of this kind worked from 2006 to 2011 and are reported slightly negative after.

## Data

VIX, 3-month VIX (VIX3M), VIXY and SPY from Yahoo, daily, free. VIXY holds the two nearest VIX futures. Everything is above Treasury bills. VIXY's own fee (about 0.9% a year) helps a short and is not taken out.

## Rules

- **Signal at the close:** VIX divided by VIX3M. Below 1 the curve slopes up; above 1 it is inverted.
- **Trade at the next open**, VIXY, back to target size every day.
- **Loss cap by size: 10% of the account in VIXY.** If VIXY doubles overnight, the account loses 10%. Its largest one-day rise since 2011 is 43%.

| Version | Slope below 1 | Inverted |
|---|---|---|
| 1. Short, out when inverted | short | out |
| 2. Short, long when inverted | short | long |
| 3. As 1, share risk hedged | short, and short SPY by the beta of the past 60 days | out |
| 4. As 1, only when VIX is falling | short if the [10-day regime](strategy-vol-direction.md) is falling, else out | out |

- Shown as well: each with short entries only below 0.95 and 0.90 (12 combinations in all), and always short.
- **Costs:** 0.10% of each VIXY trade, 0.01% for SPY, and 3% a year to borrow VIXY. The borrowing fee and spreads are assumptions. Stress case: 0.30% and 6%, near what futures cost.

## 2011 to 2023: pass mark, all required

1. The return beyond SPY's own moves (slope from daily returns) has a chance under 5% of being this good with no edge, over **16 tries** (12 here, always short, and the three short-volatility indexes measured before).
2. That return is above zero in both halves (split July 1, 2017), in the stress case and without its best quarter.
3. A higher Sharpe than SPY, and a worst fall no deeper than SPY's at the same volatility.

## 2024 to December 24, 2026: one look

All four main versions are run once, whatever happened before, as told to Alfredo. **Confirmed** if it made money, and its return beyond SPY is above zero with its whole 95% range and in the stress case. **Dropped** if it lost money or that return is zero or below. **Open** otherwise. A version passes only with both the pass mark above and "confirmed". A good result here does not rescue one that failed before.

## Known in advance

- Losses come in sudden jumps. Years without one flatter every short version.
- On February 5, 2018 VIX futures kept rising after the 4 PM close; the daily close misses part of it, but the next open has it.
- A real broker could raise margin or recall borrowed shares at the worst time. Taxes are ignored.
