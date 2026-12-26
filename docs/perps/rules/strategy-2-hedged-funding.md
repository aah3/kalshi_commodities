# Strategy 2: hedged funding. Frozen rule

Written and committed on 2026-12-26, before any result was seen. Code:
`perps/hedged.py` (rule) and `perps/strategy2.py` (test). If a rule here and the
code disagree, the run does not count.

## Rule tried: 1, on three markets in order: gold, BTC, XRP

Short the perp and hold the same dollar value of a fund that owns the asset.

- **When:** each US trading day at 14:30 ET, when the fund market is open. Both legs trade at that moment.
- **Enter** when the past 14 days' average daily funding, times 30, is at least the cost of getting in and out of both legs. Needs 14 days of history first.
- **Leave** when that 14-day average is below zero.
- **Re-set** both legs to their starting shares once the perp has moved 10% either way since the last set.
- Funding paid at or before 14:30 ET that day is known; nothing later is.

The entry and exit conditions are from the brief. The 10% re-set, the funds and the
collateral below are my choices, fixed here and not tuned.

| Market | Fund held | Collateral on Kalshi, share of the short | Cost hurdle in and out, both legs |
|---|---|---|---|
| Gold | GLDM (0.10% a year) | 50% | 4.8 bp |
| BTC | IBIT (0.25%) | 50% | 30.1 bp |
| XRP | Bitwise XRP (0.34%) | 75% | 40.0 bp |

XRP gets more collateral because Kalshi liquidates it sooner (maintenance about 27%,
against 16% for BTC and 5% for gold).

## Costs

- Perp: taker fee of the lowest FCM tier (gold 0.72 bp a side, crypto 12), and Kalshi's own bid and ask at that minute.
- Fund: half its spread each way. Spreads are 1.4 bp GLDM (one cent on $71.79), 4 bp IBIT (issuer's 30-day median, 2026-12-24) and 11 bp Bitwise XRP (same, 2026-12-23). Broker commission zero. The yearly fund fee is already in its price.
- The cost hurdle uses those spreads and Kalshi's 90th-percentile spread. That spread was measured on the same months, a small use of hindsight.
- Interest: the whole account, fund plus collateral, gives up the 13-week Treasury bill rate on every day in the trade. Kalshi is assumed to pay nothing on collateral.
- Kalshi's help pages now quote 3.65% a year on perps cash, variable, plus a temporary 7% offer. I could not find when either began, or whether they cover accounts at an FCM. The 3.65% case is shown and does not decide. The 7% offer is left out.
- $10,000 account, which is 1.5 times the hedge for gold and BTC and 1.75 times for XRP. All returns are on that whole amount, above Treasury bills.

## What the result can and cannot be

Kalshi has only about three months of gold and seven of BTC and XRP, so there is no
separate test period and Binance funding cannot stand in. **This is a yield estimate.
It cannot pass; it can only fail or earn a recorder.**

A market **fails** if any of these is true:

1. Funding received is less than twice the trading costs (cost check).
2. Net return above bills is zero or less.
3. The 95% range of its mean includes zero (whole weeks resampled).
4. Net return is zero or less at 1.5 times the trading costs, or without its best month.

Shown for comparison: doing nothing (zero by construction), holding the fund alone,
always being in the trade, and the same trade with both legs reversed. The brief's
random direction makes no sense for a trade that is only ever one way round, so the
reversed trade replaces it. None of these counts as a variant.

## Liquidation check

The fund cannot be sold at night or on weekends, and cash from a sale arrives a
trading day later, so the short can be liquidated while the hedge is in profit.

- Largest rise in the perp that the collateral survives, fresh and after a 10% drift.
- How often prices rose more than that from one 14:30 ET to the next trading day's, and to the one after: Binance BTC and XRP since 2020, Binance gold since 2025, and GLD daily since 2004.
- The thinnest margin actually reached in the Kalshi test.

Crypto history includes 2020-21, wilder than the test months. A market where this
would have happened is reported with that count, whatever its yield.
