# A small volatility sleeve beside the ETFs. Frozen rule

Written and committed 2026-12-30 ET, before any combined result was seen. Claude's suggestion, approved by Alfredo.
Code: `perps/strategy_vol_sleeve.py`. If a rule here and the code disagree, the run does not count. Cannot be traded on Kalshi.

**Question.** Selling volatility did not win alone. Does a small amount of it improve a stock portfolio?

**What is already known.** The sleeves are old tests, so this is not fresh evidence. Adding a small sleeve helps, for the same risk, only if it earns something beyond the ETFs' own moves. The earlier tests measured that one by one and found nothing reliable. What is new here: the three together, the effect on the worst falls, and hedged straddles on 2024 to 2026, which have never been run.

## Portfolio

- **Stocks:** 100% in SPY, QQQ and IWM, a third each, evened out weekly. Returns above Treasury bills.
- **Sleeve on top:** options and VIXY shorts need margin, not cash, so the stocks stay at 100%. Weekly return is the stocks' plus the sleeve's times its size.

| Sleeve | Rule, unchanged from its own test |
|---|---|
| 1. Short VIX futures | [VIXY short, out when the curve is inverted](strategy-vix-curve.md) |
| 2. Put spreads | sold every week, 0.25/0.10 delta, 4 weeks, on the three ETFs ([rule](strategy-vol-regimes.md)) |
| 3. Hedged straddles | sold every week, about 30 days, hedged daily, on the three ETFs ([rule](strategy-vol-hedged.md)) |
| 4. All three | a third of the risk each |

VIXY uses the plain version, not the one that did best to 2023. Its last day in a week is matched to the options' day.

**Size:** each sleeve is scaled to swing 3% a year on its own over 2013 to 2023, about a sixth of the stocks. The same scale is used from 2024. Also shown at 1.5% and 6%.

**Costs:** options fill halfway between the middle and the far side, with fees (half of all costs for straddles). High costs: crossing the whole spread, and VIXY's stress case. Before costs is shown too.

## How it is judged

The portfolio is compared with **the ETFs alone, sized to the same volatility**. The gap between the two is the improvement.

2013 to 2023, all required:

1. What the sleeve earns beyond the ETFs' moves has a chance under 5% of being this good with no edge, over 186 tries (170 on options before, 12 on the VIX curve, 4 here).
2. The improvement is above zero in both halves (split August 15, 2018), at high costs, and without its best quarter.
3. The portfolio's worst fall is no deeper than that of the ETFs at the same volatility.

2024 to December 24, 2026, one run: **confirmed** if the improvement is above zero with its whole 95% range and at high costs; **dropped** at zero or below; **open** otherwise. A sleeve needs both periods.

Also shown, not judged: both periods together, February to March 2020, all of 2022, August 2024, and how often sleeve and stocks lose together.

## Known in advance

- Values are weekly, so falls inside a week are missed.
- Sleeves lose when stocks do. A sleeve sized on a calm average can lose far more than 3% in a shock.
- Margin calls and taxes are ignored.
