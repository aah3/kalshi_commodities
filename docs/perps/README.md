# Kalshi perps: data set and tests

Question: does any strategy on Kalshi's energy, metals or crypto perps make
money after all costs? Results so far are in [RESULTS.md](RESULTS.md).

`perps/` is separate from the rest of the repository. It uses only public
endpoints, reads no keys and does not import the order code in `margin/`.

```bash
python -m perps download   # resumable: finished windows are never fetched twice
python -m perps snapshot   # instrument list and live books only
python -m perps.depth_log FOLDER   # add order book sizes for WTI, Brent, gold and silver to a log
python -m perps clean      # raw responses to parquet, about 30 seconds
python -m perps report     # rebuilds docs/perps/tables
python -m perps selfcheck  # the backtester's three checks, about 15 seconds
python -m perps.strategy1 report    # statistics and P&L chart, no new test
python -m perps.strategy2 --report
python -m perps.databento quote     # dated futures; buying is a separate step
python -m perps.strategy3 report    # energy carry, needs that data
python -m perps.strategy_intraday report   # gas report day, oil's last half hour
python -m perps.strategy5           # Sunday oil reopen, a few seconds
python -m perps.strategy_events report     # after major events: Fed, CPI, jobs, wars, selloffs
python -m perps.strategy_fade report       # against the first move after scheduled news
python -m perps.strategy_fade_products report   # the same bet on gasoline and diesel futures
python -m perps.strategy_pairs report      # pairs by cointegration and copula, about two minutes
python -m perps.strategy_crossover report  # 20/50-day averages with and without RSI, under a minute
python -m perps.strategy_energy_hedge    # short energy perps against futures; --quotes for bought minute quotes
python -m perps.study_reversal run          # do moves reverse, from one minute to one year; about 90 seconds
python -m perps.study_vol_shock run          # after download: volatility spikes and price rebounds; ten seconds
python -m perps.study_vol_selling run        # after its download step: what sellers of volatility earned; a few seconds
python -m perps.strategy_vol_selling build    # straddles and iron condors at bought option quotes, about two minutes
python -m perps.strategy_vol_hedged implied    # implied volatility of every option bought; then build, about two minutes
python -m perps.strategy_puts_collars          # puts and collars against holding the ETFs, about a minute
python -m perps.strategy_put_spreads           # put spreads by expiry and volatility, about a minute
python -m perps.check_put_spreads build        # the same only in high volatility, 2024 to 2026
python -m perps.strategy_vol_regimes legs     # options by volatility regime; then build and charts, about three minutes
python -m perps.strategy_vol_direction build   # the same with rising and falling volatility; then charts, about a minute
python -m perps.check_vol_direction build     # calls and put spreads by regime on 2024 to 2026; or sizing, 2013 to 2023
python -m perps.vix_curve build                # trading the VIX futures curve, 2011 to 2023; then check (2024 to 2026) and charts
python -m perps.strategy_vol_sleeve sleeves    # a small volatility sleeve beside the ETFs; then build and charts, about a minute
python -m perps.strategy_covered_calls sales  # covered calls on SPY; then build and charts, about two minutes
python -m perps.strategy_call_backspread trades  # sell one SPY call, buy two higher; then build and charts, about three minutes
python -m perps.grain_options quote           # price of the corn and soybean option quotes; buy costs money and needs a yes
python -m perps.strategy_grain_vol trades     # sell corn and soybean volatility, hedged daily; then build
python -m perps.study_gpr paper             # replication of a Gaussian process WTI paper; about 45 minutes
python -m perps.oil_news news               # then positions and markets: articles for the next line, about 3 minutes
python -m perps.study_sentiment paper       # replication of a news sentiment WTI paper; then later, explain, report; about 5 minutes
python -m perps.headlines collect           # timed news headlines from GDELT, 2015 on, about 40 minutes
python -m perps.news_index score FACTOR     # news risk index; factors are listed in perps/news_factors.py
python -m perps.study_news_risk links FACTOR   # also quality, audit, robust, periods, shocks, trade, report
python -m perps.balances steo                 # EIA stock forecasts as first published; then wasde (USDA) and clean
python -m perps.strategy_supply_gap agree     # supply gap; then build, report (check stays shut unless build passes)
python -m perps.strategy_hedgers build         # after python -m perps.hedgers: following CFTC hedger positions; then report, under a minute
python -m perps.metals_momentum build          # curve momentum on eight new markets; then report, under a minute
python -m perps.strategy_silver_hedge          # hedged funding on silver; refuses before May 27, 2027
python -m perps.strategy_silver_resting download   # then reversal, then fills: silver reversal with resting orders
python -m perps.weather_download forecasts # NOAA forecasts at US and European cities, about 40 minutes
python -m perps.strategy_weather explain   # weather against prices, hindsight; report gives the trading rules
```

Data lives in `data/perps/`, which git ignores. `raw/` holds each response
unchanged (gzipped) and `clean/` holds the parquet. `tables/manifest.csv` lists
every raw file with its URL, fetch time and SHA-256.

## Rules the data follows

- Times are UTC. Columns ending in `_et` are derived with the time zone database.
- `end` is when a candle closed, so a signal may use it from that moment on.
- A bid of 0, an ask of 922337203685477.5807 and a null are all "no quote".
- Nothing is filled across gaps or closed hours.
- `in_session` is false for candles Kalshi publishes while a market is closed.
  They hold leftover orders, sometimes thousands of basis points apart. Never
  trade or compute a signal on them.
- Volume is stored but is not used for signals or capacity.

## Facts checked against the source

| Fact | Finding | Source |
|---|---|---|
| Fees, lowest tier, taker / maker bp a side | crypto 12 / 2, energy 2.4 / 0.4, metals 0.72 / 0.12 when cleared through an FCM member. A self-clearing member pays 4 / 2, 0.8 / 0.4, 0.24 / 0.12 | [CFTC filing, Oct 2026](https://www.cftc.gov/filings/orgrules/rules10182634487.pdf), [Dec 2026](https://www.cftc.gov/filings/orgrules/rules12152670681.pdf) |
| Funding deadband | $0.0001 a contract in energy, 1 bp in crypto, 0.2 bp in metals. The smallest payments in the data agree | [Kalshi help](https://help.kalshi.com/en/articles/15357613-how-funding-works), `tables/funding.csv` |
| Metals funding days | Every day, not only weekdays | `tables/funding.csv` |
| Weekly closure | Every market, crypto included, stops from about 3 to 5 AM ET on Thursday | `tables/coverage.csv`, 1-minute candles |
| WTI, Brent, Henry Hub index | Constant one-month blend of two futures months | [WTI](https://www.cftc.gov/filings/ptc/ptc10072632195.pdf), [Brent](https://www.cftc.gov/filings/ptc/ptc11132652394.pdf), [gas](https://www.cftc.gov/filings/ptc/ptc11122652305.pdf) |
| RBOB and diesel index | Not constant maturity: rolls in five steps, business days 5 to 9 | [RBOB](https://www.cftc.gov/filings/ptc/ptc12092666588.pdf), [Kalshi help](https://help.kalshi.com/en/articles/19008072) |

## Tables

`coverage`, `gaps`, `spread`, `spread_by_hour`, `depth`, `funding`,
`funding_by_month`, `tracking`, `tracking_by_month`, `spot_check`,
`instruments`, `manifest`. Ranges are 95%, from resampling whole weeks.
Weekday 0 is Monday.

## Backtester

`perps/backtest.py` follows a table of target weights. Strategies live in their own files.

- **Timing:** a decision at time T uses candles closed by T and trades at the open of the next candle.
- **Prices:** buys pay the ask, sells get the bid, plus fees on each side and optional slippage. Quotes more than 50 bp apart count as missing, and the order waits. Outside prices are charged Kalshi's 90th-percentile spread.
- **Funding:** paid by whoever held just before the funding time, cut down to $0.0001 a contract as Kalshi does. Outside data runs three ways: zero, the source's own, and stressed, where every position pays the 90th percentile of a Kalshi day's funding.
- **Margin:** Kalshi liquidates at maintenance margin, which is initial margin divided by 1.3. The check uses the worst quote inside each candle and closes everything. Kalshi closes only part of a cross-margin account, so this is the harsher case. Leverage above 2x is refused.
- **Resting orders:** `limit_orders` fills only when a trade goes through the price, and reports filled, missed and rejected orders with what happened next.
- **Dated futures:** `perps/futures.py` builds returns one contract at a time. A roll charges both legs.
- **Ranges:** `perps/stats.py` resamples whole weeks and widens the range when there are few of them.

Known limits: margin rates are today's, not historical. Orders do not move the
price, so size must stay small against the measured depth.

`python -m perps selfcheck` runs the three checks on real Kalshi candles and
writes `tables/selfcheck.csv`. The same checks on made-up prices are in
`tests/test_perps_backtest.py`.

## Reporting a strategy

`perps/tearsheet.py` gives every strategy the same statistics and chart. Build one
`Reading` per line of the results table and call `tearsheet.save(name, title, readings)`.
`report()` in `perps/strategy1.py` is the example to copy.
