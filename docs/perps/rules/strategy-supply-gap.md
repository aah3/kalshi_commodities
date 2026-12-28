# Supply gap: is supply tighter than the market thinks? Design, before any return was computed

Draft of 2026-12-28. Alfredo asked for a factor that captures expected supply or demand shocks the market has not fully priced, traded for the
medium term. It is frozen once the crop reports are loaded and before returns are computed; the only thing still open is marked **open**.

**Idea.** Score how tight official forecasts say each market will be. Score how tight the market already treats it. Trade the difference, one to three months.

## Our view, from forecasts exactly as first published

| Markets | Source | Expected stocks |
|---|---|---|
| WTI, Brent, gasoline, diesel, gas | EIA Short-Term Energy Outlook, 231 monthly files, Oct 2007 to Dec 2026, none missing | Six months ahead: US crude, rich-country (OECD) oil, US gasoline, US diesel and heating oil, US gas |
| Corn, wheat (Chicago, Kansas), soybeans, meal, soybean oil | USDA monthly crop report (WASDE), files as published since Apr 2010 | End-of-season stocks as a share of use; US and world averaged where both exist |
| Cattle, hogs | Same USDA report | They keep almost no stock, so expected output over the next three quarters against a year earlier |

- **Level:** minus the log of expected stocks against the average of the same month in the three years before (crops: the two seasons before), all from the same report.
- **Revision:** minus the log change over three months in the forecast for the *same* future month or season. This is the shock part.
- Each is measured against that market's own past (average and standard deviation of all earlier months, at least 36, limited to 3). **View** is their average.
- The revision is also split into supply (output, imports, opening stocks) and demand (use), kept in separate columns. The split explains results and is not traded.
- **Open:** Kansas wheat needs stocks by wheat class in every report. If they are not there, Kansas wheat is dropped.

## The market's view, from dated futures

- **Curve:** log price of the nearest contract at least 45 days from expiry less that of the contract closest to 12 months later, so the season cancels out.
- **Move:** that contract's return over the past three months, rolled, never across two contracts.
- Both measured against the market's own past in the same way. **Market** is their average.

## The gap

Each month end, View is fitted on Market across all markets. **Gap** is what the fit leaves over: tightness in the forecasts that prices do not show.
A plain difference, View less Market, would amount to betting against carry and momentum, which have paid in published research, so it is not used.

## Trade, 2 readings

- Signal at the last session of the month. Both reports are out by mid-month, so everything used is at least two weeks old. Fill at the next session's settlement.
- Long the four markets with the largest gap, short the four with the smallest, each sized to the same volatility (past 60 sessions). At most two of the four oil markets on a side. Book aimed at 10% yearly volatility.
- **Reading A:** hold one month. **Reading B:** hold three months, a third of the book renewed each month.
- **Costs:** one tick and $2.50 per contract each way, rolls included.
- If a month has no report (Oct 2013, Jan 2019 and Oct 2025 for crops), the last one is kept.

## Checks before any return

- View and Market must agree on average: pooled correlation above 0.2. If tight forecasts do not go with a tight curve, the view is measured wrongly.
- At least 70% of these must show the right sign: oil glut 2015, oil glut spring 2020, oil tightness 2022, gas glut 2020, gas tightness 2021-22, gas glut 2023, corn and soybean tightness 2021, wheat tightness 2022, hog tightness 2014.
- If either fails, stop there and report it.

## Pass, all required

1. **July 2013 to December 2023:** yearly Sharpe after costs with a 97.5% range above zero (two readings), and above zero at double costs. Otherwise stop.
2. **2024 to 2026, opened once:** above zero after costs, also without its best month.

Shown beside it, not judged: View alone, Market alone, energy and farm markets apart, supply and demand parts, results with carry and momentum held fixed, the statistics table and cumulative chart.

## How much can this test tell us?

- With ten and a half years, a strategy needs a Sharpe of about 0.7 to clear mark 1. A truly good one, at 0.6, would pass everything only about one time in three; one with a Sharpe of 1.0 about four times in five. With no edge at all, about one try in 80 passes.
- So a failure means "not strong enough to see", not "no edge".
- Energy prices to 2026 have been used here by about 20 strategies. No crop or livestock price has been used at all, apart from wheat and corn funds in the news study, so those are the cleaner half.

## Limits known now

- **13 markets, not 20.** No free first-published stock record was found for metals, and coffee, sugar, cocoa and cotton curves start only in late 2018 and cost about $1,000. Both are left out.
- These reports are public and widely read. The bet is that prices take months to absorb them, which published work on crop reports makes doubtful for the first reaction.
- EIA makes its stock forecasts knowing current prices, so part of the view may already reflect the market.
- News scores are left out of this version. They start in 2016 and would add more tries. They are a second step only if this one passes.
- Kalshi lists the energy markets only, so a pass would point to futures first.

**No other horizon, weighting, number of markets or holding time will be tried to rescue a result.**
