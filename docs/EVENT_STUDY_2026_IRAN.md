# Event study: 2026 Iran shock and the Brent pricing gap

Research only. This note does not recommend a live order.

## Question

After the 28 February 2026 Iran shock, did Brent under-price scarcity on the
first print, and which public series confirmed the later grind higher?

## Sources and timestamps

| Series | Source | Last observation used | Notes |
|---|---|---|---|
| Brent spot | FRED `DCOILBRENTEU` | 2026-12-15, 83.33 | Daily EIA-sourced spot. 16–18 Dec prints were not in the download. |
| WTI spot | FRED `DCOILWTICO` | 2026-12-15, 77.73 | Same calendar as Brent. |
| US crude stocks ex-SPR | EIA `WCESTUS1` public hist page | Week ending 2026-12-11, 422,481 thousand barrels | Release date on the page: 2026-12-16. Next release: 2026-12-23. |
| WTI managed money | CFTC disaggregated `72hh-3qpy`, contract `067651` | 2026-12-16, net −645 | Market name is now `WTI-PHYSICAL - NEW YORK MERCANTILE EXCHANGE`. |
| News intensity | GDELT DOC 2.0 TimelineVol | Unavailable for this run | Timeline request timed out / rate-limited. RSS ingest still works for headlines. |

Study clock: 19 December 2026. Reproduce with:

```bash
python cli.py energy-ingest
python cli.py energy-event-study
python cli.py energy-event-study --offline
```

`--offline` uses `tests/fixtures/energy/event_study.json`. Live mode reads
`data/energy/history/` when present, otherwise the public sources above.

## Price path

| Date | Event | Brent | WTI | Brent−WTI |
|---|---|---|---|---|
| 2026-02-27 | Last pre-war print | 71.32 | 66.96 | 4.36 |
| 2026-03-02 | First post-war print | 77.24 | 71.13 | 6.11 |
| 2026-03-31 | March grind | 126.69 | 102.86 | 23.83 |
| 2026-04-07 | Peak in this sample | 138.21 | 114.58 | 23.63 |
| 2026-04-08 | Ceasefire window | 122.11 | 96.17 | 25.94 |
| 2026-04-17 | Hormuz open claim | 98.63 | 85.91 | 12.72 |
| 2026-04-29 | April rebound | 124.16 | 110.47 | 13.69 |
| 2026-10-23 | October risk rebuild | 128.30 | 109.72 | 18.58 |
| 2026-12-15 | Latest FRED print | 83.33 | 77.73 | 5.60 |

Window returns:

| Window | Brent | WTI |
|---|---|---|
| 27 Feb → 2 Mar | +8.30% | +6.23% |
| 2 Mar → 31 Mar | +64.02% | +44.61% |
| 27 Feb → 7 Apr | +93.79% | +71.12% |
| 7 Apr → 8 Apr | −11.65% | −16.07% |
| 8 Apr → 17 Apr | −19.23% | −10.67% |
| 17 Apr → 29 Apr | +25.88% | +28.59% |
| 1 Oct → 23 Oct | +11.74% | +9.97% |
| 18 Nov → 15 Dec | −10.28% | −10.46% |

First-print share of the later peak move:

`(77.24 − 71.32) / (138.21 − 71.32) = 8.85%`.

The opening jump did not finish the repricing.

## Did public series confirm the grind?

**Brent itself.** After the first print, Brent kept rising for most of March
and reached 138.21 on 7 April. A desk that treated 77 as the full war premium
was early.

**Brent−WTI.** The spread widened from 4.36 on 27 February to 6.11 on 2 March
and 23.83 on 31 March. That is the seaborne / Hormuz confirmation: Atlantic
barrels richened versus inland US crude. From 2 March to 31 March the spread
widened by 17.72.

**US crude stocks.** Commercial stocks did not confirm Gulf scarcity in March.
They built:

| Week ending | WCESTUS1 (thousand barrels) |
|---|---|
| 2026-02-27 | 439,279 |
| 2026-03-06 | 443,103 |
| 2026-03-13 | 449,259 |
| 2026-03-20 | 456,185 |
| 2026-03-27 | 461,636 |
| 2026-04-17 | 465,729 |
| 2026-12-11 | 422,481 |

March builds happened while Brent was in the steepest part of the rally. US
stocks were a local or lagging series for this shock.

## Inventory surprise vs subsequent Brent

Surprise is the weekly stock change minus the mean of the prior four weekly
changes. Release is proxied as week-ending Friday plus five days. Sample:
45 scored 2026 weeks.

| Surprise type | Mean next 5-session Brent return |
|---|---|
| Draw surprise (`surprise < 0`) | +0.59% |
| Build surprise (`surprise > 0`) | +1.66% |

Build surprises were followed by *higher* average Brent returns than draw
surprises. That is the opposite of a simple US-inventory trading rule, and it
matches the March tape: stocks rose while the war premium was still being
priced.

March examples:

| Week ending | WoW change | Surprise | Brent 5-session |
|---|---|---|---|
| 2026-03-06 | +3,824 | −921 | +29.80% |
| 2026-03-13 | +6,156 | +2,588 | −7.58% |
| 2026-03-20 | +6,926 | −435 | +9.55% |
| 2026-03-27 | +5,451 | +356 | −0.41% |

The 6 March +29.80% print is the war grind, not evidence that a small draw
surprise caused the rally.

## News intensity vs realized volatility

The live GDELT TimelineVol pull was unavailable on 19 December 2026, so this
run cannot score news intensity against realized vol. The offline fixture
contains only four intensity points and is not a substitute for a full
timeline. Headline ingest from BBC and Google RSS succeeded; EIA RSS returned
HTTP 403 from this environment.

Until a cached GDELT timeline exists, treat news as a confirmation overlay,
not a scored leading feature.

## Features that led price

| Feature | Value | Led price? | Why |
|---|---|---|---|
| First-print share of peak move | 8.85% | Yes | The opening jump left most of the later peak unpriced. |
| Brent−WTI widening, 2 Mar → 31 Mar | +17.72 | Yes | Confirmed a seaborne shock rather than a US glut. |
| US crude stocks | March builds | No | Stocks rose through the rally and did not lead Brent. |
| Inventory surprise, 5-session | Builds beat draws | No | Sign was wrong for a scarcity rule in this sample. |
| GDELT intensity vs vol | Not scored | Unknown | Timeline missing on this run. |

## Conclusion

Brent under-priced scarcity after 28 February 2026. The first print captured
less than 9% of the move to the 7 April peak. Continued Brent gains and a
widening Brent−WTI spread confirmed the grind. US inventories did not.

That is a research finding for Phase 2 costed tests. It is not a live trading
instruction.
