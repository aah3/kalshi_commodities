# Data sources

Prefer official free APIs. Cache every pull. Never scrape a paid terminal.

Register keys in `.env`. Do not commit secrets.

## Free, use now

| Need | Source | Key | Series / endpoint | Notes |
|---|---|---|---|---|
| Brent / WTI spot history | [FRED](https://fred.stlouisfed.org/) | Optional `FRED_API_KEY`; CSV works without a key | `DCOILBRENTEU`, `DCOILWTICO` | Daily, EIA-sourced. Lags a day or two. |
| US crude stocks, Cushing, SPR | [EIA API v2](https://www.eia.gov/opendata/) | Free `EIA_API_KEY` | `petroleum/stoc/wstk`: `WCESTUS1`, `W_EPC0_SAX_YCUOK_MBBL`, `WCSSTUS1` | Weekly, Wednesday. Values often thousand barrels. |
| US crude stocks history, keyless | [EIA hist page](https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WCESTUS1&f=W) | None | `WCESTUS1` | Fallback when the API key is missing or EIA returns 403. Parser accepts the public HTML table. |
| US crude stocks history, FRED | [FRED](https://fred.stlouisfed.org/) | None | `WCESTUS1` | Second fallback if the EIA hist page is blocked. |
| US crude production, imports, exports | EIA API v2 | `EIA_API_KEY` | petroleum supply / move routes | Free physical-flow proxy. |
| US crude exports history, keyless | [EIA hist page](https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WCREXUS2&f=W) | None | `WCREXUS2` | Weekly thousand barrels per day. Snapshot uses this when no freight CSV is present. |
| EIA STEO outlook | EIA API v2 | `EIA_API_KEY` | `steo` | Monthly balances and price outlook. |
| CFTC positioning | [CFTC Socrata](https://publicreporting.cftc.gov/) | None | Disaggregated futures-only `72hh-3qpy`, contract `067651` | Weekly. Query by contract code; the WTI market name string has changed. Managed money net is the speculative gauge. |
| Headline flow | [GDELT DOC 2.0](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) | None | `api/v2/doc/doc` | Rate-limit ~1 req / 5s. Cache 30 min. |
| Headlines | Public RSS | None | EIA, BBC Middle East, Google News query feeds | Deduplicate. Store URL, title, time. |
| Kalshi book, funding, marks | Existing recorder | Kalshi keys | `KXBRENTFUTURE`, `KXWTIFUTURE`, products | Already in this repo. |
| Baker Hughes rigs | Baker Hughes public files | None | NA rig count | Weekly US supply impulse. Phase 1 ingest. |

## Curve and freight: free proxies, paid truth

Official ICE Brent and NYMEX WTI curves, Dated Brent, and Baltic freight are
the professional series. They are not fully free.

| Need | Free proxy in this framework | Paid upgrade later |
|---|---|---|
| Curve slope | EIA NYMEX WTI contract 1–2 hist pages stop after 5 April 2024. Yahoo delayed continuous futures remain a later free check | ICE / CME official settlements |
| Physical tightness | FRED Brent spot vs Kalshi / futures; EIA stocks | Dated Brent, CFD diffs |
| Freight | EIA crude imports/exports; optional `data/external/freight.csv` | Baltic TD3C, Kpler, Vortexa |
| Tanker tracking | News + GDELT intensity on Hormuz / Red Sea | AIS vendors |

If you have a freight CSV, drop it at `data/external/freight.csv` with columns
`date,route,rate,unit`. The snapshot loader will attach the latest row.

## News and the pricing-gap idea

The 2026 Iran shock is the teaching case: the first jump did not finish the
repricing. A usable news system therefore stores:

1. Event time
2. What changed physically: exports, freight, insurance, SPR, spare capacity
3. What the curve, diffs, and inventories did over the next sessions
4. Whether the expert said "under-priced scarcity" or "premium already in"

GDELT and RSS give coverage and headlines. They do not give a true oil price
forecast. The oil expert must cite the snapshot, not invent barrels.

## Keys

```
EIA_API_KEY=
FRED_API_KEY=
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
GEMINI_API_KEY=
AWS_BEARER_TOKEN_BEDROCK=
ENERGY_LLM_PROVIDER=openai
ENERGY_LLM_MODEL=gpt-5.4
```

FRED CSV ingest works without `FRED_API_KEY`. EIA API ingest is skipped without
`EIA_API_KEY`; `WCESTUS1` history still loads from the public EIA hist page or
FRED. The rest of the snapshot still builds.

History ingest writes JSON under `data/energy/history/`. Use
`python cli.py energy-ingest` or `--loop --interval 3600` for a scheduled pull.

## Cache

Default cache: `data/energy/cache/`. JSONL history: `data/energy/`. Both stay
out of git with the rest of `data/` runtime output. Fixtures for tests live
in `tests/fixtures/energy/`.
