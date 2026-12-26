# Trading after major events. Frozen rule

Written and committed on 2026-12-26, before any return around these events was computed for
this work. Code: `perps/events.py` (rules) and `perps/strategy_events.py` (test). If a rule here
and the code disagree, the run does not count.

The idea, as Alfredo asked: after an event, is there still something to trade once the first
reaction is over? Every entry is **after** the first reaction. Holding through the news was a
different test (`strategy-announcements.md`) and is not repeated.

## Events, three families

| Family | Events | Source |
|---|---|---|
| Scheduled | Fed statements, CPI, jobs reports, Conference Board consumer confidence | `announcements.csv`, `events_scheduled.csv` |
| Geopolitical | Spikes in the daily geopolitical risk index of Caldara and Iacoviello (GPRD) | matteoiacoviello.com |
| Selloff | S&P 500 closes 3% or more below the day before | Yahoo, ^GSPC |

- **Geopolitical spike:** the index is above the mean plus 3 standard deviations of its previous 365 days, with no other spike in the previous 30 days. The index counts newspaper articles, so a spike on day d is about news of day d-1 or d.
- **Selloff:** no other such day in the previous 30 days. This is what catches Covid, which has no start date and is not geopolitical.
- No event is added or removed by hand. Missing an event people remember is a cost of having a rule.
- The geopolitical index is published on Mondays and can be revised. It picks past events for study. **A live signal could not have used it on the day.** The other two families can be traded live.
- Consumer confidence dates before September 2008, from December 2017 to August 2018 and from January 2022 to August 2023 were not confirmed: the last Tuesday of the month is used, which held for every confirmed month but one outside December. Unconfirmed Decembers are left out.

## Markets

WTI, Brent, Henry Hub gas, gold, silver, BTC, ETH. Funds (USO, BNO, UNG, GLD, SLV) above Treasury
bills and Binance prices stand in for the perps, as in strategy 1. **A pass is provisional** until
repeated on dated futures or Kalshi prices.

## First reaction

The return from the last close before the event to the first close on or after it, divided by the
market's daily volatility (60 trading days ending before the event, scaled by the square root of the
trading days spanned). Called z. For geopolitical spikes "before the event" means before day d-1.
Closes are 4 PM ET for funds and 21:00 UTC for crypto, on days the funds trade.

## Trades: 3 rules, 15 readings

Orders go in after that close and fill at the next open. Size: 40% yearly volatility divided by the number
of markets in the reading, total capped at 2x. A newer signal in the same market replaces the
old one. No stop.

**F. Follow-through.** If |z| is 1 or more, trade in the direction of z. Hold 5 trading days after scheduled
events and 10 after the other two. 3 families x energy, metals, crypto = **9 readings**.

**L. Laggards.** The leader is the market with the largest |z|, which must be 1.5 or more. For each other
market, the expected reaction is the leader's z times the slope of that market's z on the
leader's z over earlier events of the same type only (at least 12 for each scheduled type, 8 for
the other families). If the expected size is 0.5 or more and the market has done less than a quarter of it, or
gone the other way, trade it in the expected direction. Same holds. All seven markets together, 3
families = **3 readings**.

**I. Same day, scheduled only.** The first reaction is the move from 5 minutes before the release to 30 minutes
after. If it is at least one standard deviation of that same clock window over the previous 60 weekdays,
follow it from 30 minutes after until 4 PM ET, 1x the account. Gold (PAX Gold), crypto (BTC and ETH, half
each) and WTI (dated futures) = **3 readings**. Releases: 8:30 AM for CPI and jobs, 10:00 AM for confidence,
2:00 PM for the Fed. Fed days before March 2013, which had other times, are left out. WTI needs minute quotes that must be bought
first; it is counted as a try now, whether or not it is run.

Why these numbers: one standard deviation is the smallest move that can be called a reaction. Ten days is the
two weeks over which [the ECB](https://www.ecb.europa.eu/pub/economic-bulletin/focus/2024/html/ecb.ebbox202308_02~ed883ebf56.en.html)
describes oil's path after shocks. Five days is a week, half of that, for routine news. I found
published drift after Fed decisions [in bonds](https://www.nber.org/papers/w25127), and no published
rule for these markets. No other hold, threshold or event type will be tried.

## Costs

Taker fee and Kalshi's 90th-percentile spread on both sides, as in earlier tests. Zero funding in the main case;
stressed funding is shown.

## Order of testing

0. **Reaction map, before 2024 only.** For information. It cannot change any rule here.
1. **Before 2024.** Average price gain a trade must be at least twice the trading cost. If not, stop.
2. **2024 and 2025.** If the net return is not above zero, stop.
3. **2026**, opened once, for readings still alive.

## Pass mark, all required

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the average net result a trade, 2024-2026, is above zero (whole weeks resampled).
3. Net return for 2024-2026 above zero at 1.5 times the costs, without the best month, and without the best market in the reading.
4. The event matters: the average gross gain, 2024-2026, beats 95% of random sets of ordinary days in the same years, traded by the same rule. Otherwise this is only short-term momentum.
5. The chance that the best of 15 readings would do this well with no edge is under 5%.
6. At least 30 trades in 2024-2026. With fewer, the most a reading can be called is evidence.

## What is not blind

- Repository notes describe oil after the February 2026 Iran shock: Brent rose from 77 on the first print to 138 in April. I read them before writing this. 2026 is **not clean** for energy after geopolitical spikes, and its result there cannot count as confirmation.
- I know in outline how markets moved after Covid, Ukraine and October 2023. Rules rather than picked events are the defense, and only a partial one.
- 2024-2025 prices of these markets were opened by earlier tests of trend, oil volatility, gold news and metals. None traded after events, so the years are unused for this question but not unseen.
