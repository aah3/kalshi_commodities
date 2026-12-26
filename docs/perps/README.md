# Kalshi perps: data set and tests

Question: does any strategy on Kalshi's energy, metals or crypto perps make
money after all costs? This is Stage 1, the data. No strategy has been run.

`perps/` is separate from the rest of the repository. It uses only public
endpoints, reads no keys and does not import the order code in `margin/`.

```bash
python -m perps download   # resumable: finished windows are never fetched twice
python -m perps snapshot   # instrument list and live books only
python -m perps clean      # raw responses to parquet, about 30 seconds
python -m perps report     # rebuilds docs/perps/tables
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
