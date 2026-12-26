# Strategy 5, Sunday oil reopen. Frozen rule

Written and committed on 2026-12-26, before any return was computed. Code:
`perps/reopen.py` (rule) and `perps/strategy5.py` (test). If a rule here and the
code disagree, the run does not count.

## What published work says

[Coinbase Institute, What 24/7 Markets Reveal About Weekend Prices](https://ctf-images-01.coinbasecdn.net/o10es7wu5gm1/7N3Aph9UJkoEPxj3ODoK83/79fa25f75290415853c7658652bcdd1f/12.15_research_derivs.pdf)
compares Hyperliquid's weekend prices with CME's Sunday reopen, late January to 25 October 2026.
WTI's weekend price moved the same way as CME's gap on all 28 weekends counted, and
"the reopen finishes the move in the same direction". It calls that continuation small,
gives no size for it, and tests no trading rule or cost. The 60-minute exit comes from Alfredo's brief.

## Rule: 1, on 2 markets = 2 readings

1. **Weekend move:** Binance's oil perp (CLUSDT for WTI, BZUSDT for Brent), last price before
   Friday 5 PM ET to last price before Sunday 6 PM ET. On Good Friday weekend, from Thursday 5 PM.
2. **Side:** long if it rose, short if it fell. No minimum size, as in the paper.
3. **Entry:** the first usable quote from 6:01 PM ET. Kalshi's 6:00 candle opens on orders left
   from Friday, not on a price anyone could get. Its close, one minute later, is the first real quote.
   Usable means at most 50 bp wide. With none by 6:30 PM, the weekend is skipped.
4. **Exit:** the first usable quote from 60 minutes after entry.
5. **Size:** 1x the account, $10,000, each market on its own. No funding falls inside the hour.

## Data and costs

| | WTI | Brent |
|---|---|---|
| Stand-in: Binance prices, 1-minute | 5 April to 11 October | 5 April to 15 November |
| Kalshi's own quotes, 1-minute | 18 October to 20 December | 22 November to 20 December |
| Fee a side | 2.4 bp | 2.4 bp |
| Stand-in spread, entry / exit | 8.5 / 3.67 bp | 9.0 / 6.4 bp |
| Stand-in round trip | 10.9 bp | 12.5 bp |

The exit spread is Kalshi's 90th percentile over all hours. The entry spread is about its 90th
percentile at 6:01 PM on Sundays, which I measured before writing this. Only spreads, volumes
and timestamps of the reopen were looked at, never the direction of a price.

The stand-in shows whether oil keeps moving after 6:01 PM. It cannot show whether Kalshi's quote is
late, which only Kalshi's own data can. Funding does not matter here, so Binance's is not used.

## Order of testing

1. **Cost check, on the stand-in.** The average move in our favor must be at least twice the
   round trip. If not, the reading fails.
2. **Kalshi's own quotes.** Reported either way, because the brief asks for it. It cannot
   turn a failed cost check into a pass.

## Pass mark, all required

1. The cost check.
2. Average net result above zero on Kalshi's quotes, and on weekends from 1 November, after the paper's data ends.
3. The 95% range of the average net result above zero over all weekends, whole weeks resampled.
4. Still above zero over all weekends at 1.5 times the costs, and without the best weekend.
5. Above zero in the other market too.

With 10 and 5 Kalshi weekends, even a pass would mean "worth recording", not "proven".

Comparisons shown, not part of the pass mark: always long, the opposite side, and random sides
(10,000 draws). Described, not used to pick anything: the average path over the hour, and how
much of the weekend move Kalshi's entry quote already held.

No other holding time, entry time, threshold or signal will be tried.

## Known limits, stated in advance

- Everything is from 2026. There is no proper holdout.
- April to 25 October overlaps the paper's data, so the stand-in is not independent evidence.
- Top-of-book size at the reopen is not in Kalshi's history, so a $10,000 fill at the best quote is an assumption.
