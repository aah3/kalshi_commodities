# Gold around Fed and inflation news. Frozen rule

Written and committed on 2026-12-26, before any return around an announcement was computed.
Code: `perps/announce.py` (rules) and `perps/strategy_announcements.py` (test). If a rule here
and the code disagree, the run does not count.

The idea, as Alfredo approved it: trade gold in a fixed window around scheduled Fed and
inflation announcements.

## What published work says

- [Lucca and Moench (2015)](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr512.html): US shares rose 0.49% on average in the 24 hours to 2 PM ET before scheduled Fed statements, 1994 to 2011. They found nothing before inflation reports, and nothing in Treasuries. In the parts I could read, gold is not mentioned.
- [Savor and Wilson (2013)](https://faculty.wharton.upenn.edu/wp-content/uploads/2012/04/Draft20111128p_edited.pdf): shares earned 11.4 bp on days of inflation, jobs and Fed news against 1.1 bp on others, 1958 to 2009. Again shares, not gold.
- [Kurov, Wolfe and Gilbert (2021)](https://pmc.ncbi.nlm.nih.gov/articles/PMC7525326/) report, in their title, that the move before the Fed is disappearing.
- [Elder, Miao and Ramchander (2012)](https://api.mountainscholar.org/server/api/core/bitstreams/21623442-a01d-45a6-879d-d645e781e52a/content): inflation reports had no significant effect on gold's return, 2002 to 2008, and any reaction faded in under an hour. So there is no published case for following the first move.

**I found no published gold rule with a direction.** Both rules borrow their direction (long) and
window from shares: holders are paid for carrying the risk of the news. The evidence for gold is weak
before the test starts.

## Rules tried: 2

Long gold, 1x the account, $10,000, flat otherwise. No stop.

**F. Before the Fed** (Lucca and Moench). Buy at 2:00 PM ET the day before a scheduled Fed
statement. Sell at 1:55 PM ET on the day, five minutes before it.

**D. Day of the news** (Savor and Wilson). Buy at the 4 PM ET close before a scheduled inflation report
(CPI) or Fed statement. Sell at the first 4 PM close after it. News on consecutive days is one trade.

Jobs and producer-price reports are in Savor and Wilson's list but not in the idea, so they are left out.
No other window, direction, event or filter will be tried.

## Dates

`docs/perps/announcements.csv`: Fed dates from federalreserve.gov, inflation dates from the Bureau of
Labor Statistics' release archive. Rescheduled reports use the actual day, which was public
beforehand (30 October 2013, 24 October and 18 December 2025, 13 February 2026). The October 2025 report was never
published. Unscheduled Fed statements and the cancelled March 2020 meeting are listed and not traded.

## Data

- **F:** PAX Gold (PAXGUSDT on Binance), a token for one ounce, five-minute prices from September 2020. Its daily moves matched the gold fund at 0.87 to 0.96 through 2023, 0.89 in 2024, 0.98 in 2025 and 1.00 in 2026. The gaps are noise of 14 to 46 bp a day, which makes a small edge harder to see.
- **D:** the gold fund GLD, close to close, from November 2004.

**A pass is provisional until repeated on Kalshi or dated futures prices.**

## Costs

- Taker fee 0.72 bp a side and Kalshi's 90th-percentile spread, 1.96 bp: 3.4 bp a round trip. Kalshi's spread at 1:55 PM and 4 PM ET on weekdays was no wider (90th percentile 1.5 bp or less).
- Funding: every trade is open at 10 AM ET, when longs usually pay. Each such moment is charged Kalshi's average since September, 2.56 bp. This is stricter than earlier tests, which used zero in the main case. Zero and stressed (6.3 bp) are shown.
- Cash earns nothing.

## Order of testing

1. **Cost check, before 2024.** The average price gain a trade must be at least twice fees, spread and funding (about 12 bp). If not, stop.
2. **2024 and 2025.** If the net return is not above zero, stop.
3. **2026**, opened once, for rules still alive.
4. **Kalshi's own quotes, information only,** since 10 September 2026: three Fed days and four inflation reports. It decides nothing.

## Pass mark, all required

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the average net result a trade, 2024-2026, is above zero (whole weeks resampled).
3. The average move beats at least 97.5% of random picks of the same number of ordinary windows from the same years, 2024-2026. Gold rose a lot, so being long on any days made money. The 97.5% allows for two tries.
4. Net return for 2024-2026 still above zero at 1.5 times the costs, funding included.
5. Still above zero without the best month, and without the best trade.

Ordinary windows are the same length: for F, every 2 PM to 1:55 PM ending Tuesday to Friday; for D, every close to close.

## Known limits, stated in advance

- Few trades: 27, 16 and 8 for F, so F can hardly pass even if the idea is right.
- I had already read [another project's result](https://open-familyoffice.com/strategies/metals-pre-window-gold.html): long gold futures from 24 to 2 hours before Fed, inflation and jobs news lost money from July 2024 to December 2026. So 2024-2026 is not blind to me, and that points to a fail.
- Gold prices for 2024-2026 were opened before, for other rules, not this one.
- Prices around the news are modeled without extra slippage. Both exits are away from the release itself.
