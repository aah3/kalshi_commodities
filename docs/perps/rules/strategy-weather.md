# Weather and commodity prices. Frozen rule

Written and committed on 2026-12-27, before any price was set against any temperature. Code: `perps/weather_download.py` (data),
`perps/weather.py` (signals) and `perps/strategy_weather.py` (test). If a rule here and the code disagree, the run does not count.

## Question

Alfredo asked how warmer winters and hotter summers, and weather forecasts, affect the price of oil, natural gas and perhaps other
commodities. There are two separate questions:

1. **Explanation.** Do prices move with the weather? This may use actual temperatures and same-day moves. It is hindsight and cannot be traded.
2. **Trading.** Can a rule that uses only what was known at the time make money on Kalshi after costs? Only this part can pass or fail.

## What published work says

- [Temperature shock and inventory surprises](https://pmc.ncbi.nlm.nih.gov/articles/PMC4122141/) (2003-2006): colder or hotter forecasts go with higher gas and heating oil prices **the same day**. It does not test the next day.
- [Monteux, Arcuri, Gandolfi and Caselli (2025)](https://iris.unibocconi.it/retrieve/80f68941-b412-43f3-992a-2a2a701b0398/Caselli%20Gandolfi%20et%20al.pdf) (1990-2019): when two-week forecasts are very cold, buying the nearest gas contract and selling the next one made about 12% a year, before costs, with the threshold taken from the same years. Kalshi's perps have no contract months, so that trade cannot be made there and is not tested.

## Weather data

- **Forecasts:** NOAA's GEFS ensemble started at 00:00 UTC each weekday, first 3 members, 10 days ahead. To 2019 it is NOAA's rerun of version 12 over past dates, each from that day's data only. From 2020 it is what was sent out at the time.
- **Actual:** ERA5.
- **Demand:** heating degrees are how far a day's average is below 65 F, cooling degrees how far above, in Celsius steps. Averaged over 26 US metro areas by population. For diesel, which is priced like heating oil: New York, Philadelphia, Boston, Providence and Hartford.
- **Winter** is November to March and uses heating degrees. **Summer** is June to September and uses cooling degrees. No positions in other months.
- **Normal:** average actual demand within 7 days of the same date over the 10 years before.
- **Forecast bias:** the average miss at each day ahead, over the last 365 days of the same season, using only days at least 10 days old, is taken off.

## Rules tried: 3, on 3 groups of markets, giving 9 readings

The side is always the plain one: more demand than expected means buy, less means sell.

**R. Forecast change.** Compare today's forecast with the previous weekday's, over the days both cover. If the average change is at
least one standard deviation of its last 250 values in that season (at least 100), take its side for one trading day.

**O. Outlook.** Compare the 10-day forecast with normal. If the gap is at least one standard deviation, measured the same way, take its side. Hold until the gap
crosses zero or the season ends.

**S. Season so far.** After each month-end from November to February and June to August, compare actual demand over 30 days, ending 6 days before, with
normal. Take its side for the next month. No threshold.

| Group | Markets | Seasons |
|---|---|---|
| Gas | Henry Hub | both |
| Diesel | Diesel (heating oil) | winter |
| Oil | WTI, Brent, gasoline | both |

Size: 40% / yearly volatility of the past 60 days, divided by the number of markets in the group, set when a position opens. At most 2x in all. No stop.

## Timing

The 00:00 UTC forecast is complete by about 06:00 UTC, 1 to 2 AM in New York. A trade is made at **that day's** settlement, 2:30 PM ET, so the
overnight and morning reaction is missed and not counted. Rules R and O decide each trading day.

## Prices and costs

Dated futures from Databento, July 2010 to 24 December 2026, each month's contract held and rolled as in strategy 3. This matters: a continuous series shows a false
seasonal profit. Taker fee 2.4 bp a side plus Kalshi's 90th-percentile spread: a round trip costs 8.5 bp in WTI, 11.2 in Brent, 16.2 in gas, 14.5 in gasoline, 22 in
diesel. Rolls pay both legs. $10,000 account, Kalshi's maintenance margin, cash earns nothing.

## Order of testing

1. **Cost check, before 2024.** Price gains at least twice the trading costs. If not, stop.
2. **2024 and 2025.** If the net return is not above zero, stop.
3. **2026**, opened once, for readings still alive.

## Pass mark, all required

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the yearly mean return for 2024-2026 is above zero (whole weeks resampled).
3. The chance that the best of 9 rules with no edge does this well is below 5%, for 2024-2026.
4. Net return for 2024-2026 above zero at 1.5 times the costs, without the best month, and for oil with any one market left out.

Shown, not part of the mark: before costs, stressed funding, and the same trades with random direction (200 draws).

## The explanation part, decided in advance

- Same-day price move for a forecast change of one standard deviation, each market and season, all years.
- Price move over each month and each whole season against that period's actual demand less normal.
- Gold and silver as a comparison: weather should not move them. If they show a link, the method is suspect.
- How US winters and summers have changed since 1991.

These cover all years, so they show 2024-2026 too. The trading rules are frozen first and will not change.

## Known limits, stated in advance

- I know the broad history: the cold winter of 2013-14, the February 2021 freeze, the warm winters of 2011-12 and 2023-24, and gas in 2022. I have not computed any return against weather.
- Traders also use the European model and 15-day forecasts, and later runs the same morning. A GEFS change may be old news.
- The rerun forecasts differ slightly from what traders saw before 2020, and the model version changed in September 2020.
- US weather only. European weather matters for Brent, diesel and TTF gas. TTF is on Kalshi, but no history by contract month is available here.
- One winter is one observation: 16 winters cannot show a small effect.
- **No other threshold, hold, window or market will be tried.**
