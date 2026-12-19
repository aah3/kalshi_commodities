---
name: energy-data-ingest
description: Ingest free oil-market data for this framework, including EIA inventories, FRED Brent and WTI, CFTC COT, GDELT headlines, and optional freight CSVs. Use when adding or debugging data sources, API keys, or energy-snapshot.
---

# Energy data ingest

Read `docs/DATA_SOURCES.md`.

## Sources

- FRED CSV: `DCOILBRENTEU`, `DCOILWTICO` (no key required)
- EIA v2 stocks: needs `EIA_API_KEY`
- EIA hist `WCESTUS1`: keyless fallback; FRED `WCESTUS1` if EIA is blocked
- EIA hist `WCREXUS2`: keyless weekly crude exports; FRED `WCREXUS2` if EIA is blocked
- CFTC Socrata `72hh-3qpy` contract `067651`: no key
- GDELT DOC 2.0: no key, cache 30 minutes
- RSS: EIA, BBC Middle East, Google News
- Freight: optional `data/external/freight.csv`

## Rules

- Cache pulls under `data/energy/cache/`
- History writes under `data/energy/history/`
- Label missing or stale fields; do not fabricate values
- EIA stock units are often thousand barrels
- Tests parse fixtures only

```bash
python cli.py energy-snapshot --offline
python cli.py energy-snapshot --refresh
python cli.py energy-ingest
python cli.py energy-event-study --offline
```
