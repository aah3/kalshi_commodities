# Who earns the fear premium? Selling volatility on ETFs. Design, fixed before any result

A measurement to decide what, if anything, to backtest on real option prices. Alfredo's idea of
2026-12-29: volatility tends to fall back after a spike, so sell it with straddles or iron
condors on ETFs such as SPY and QQQ. This is outside Kalshi, which lists no options or volatility perps.

Code: `perps/study_vol_selling.py`. Same seven pairs, shocks and end date (2023) as `study-vol-shock.md`. 2024 to 2026 stays unopened.

## Measured

1. **Premium.** The volatility index against the volatility that followed over the next 21 trading days.
2. **Approximate straddle.** Sell a one-month straddle at the market price, hold to expiry, no hedging. Premium: 0.8 x index x square root of time.
   The index also contains dear far-out puts, so it overstates what a straddle collects. The main case takes **10% off**, a guess. Result in percent of the ETF's price, and as a share of the premium.
   Friday entries only for the losing months and the worst case; overlapping months share risk.
3. **What real sellers earned.** The Cboe S&P 500 PutWrite index (^PUT, real option prices, no trading costs) and the short VIX futures index (^SHORTVOL).
4. **Timing.** Is selling right after a shock, or when volatility is high for its past year, better than selling any day?

## Luck, for question 4 only

As in the earlier study: signals are slid against results 2,000 times. Eight comparisons: straddle result as a share of premium
after shocks (shares, oil, metals), the same against the volatility level (three), and the short VIX index 5 and 21 days after S&P shocks.
Worth a backtest of its own if the chance among all eight is under 5% and both halves agree. Otherwise, only plain, always-on selling is left to consider.

## Known limits

- No strikes, spreads, early exercise or margin. Only real option prices can give a verdict, and an iron condor cannot be measured this way at all.
- I know that short VIX products collapsed on February 5, 2018, and that sellers lost in 2008 and March 2020.
