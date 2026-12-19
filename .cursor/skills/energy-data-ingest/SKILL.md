---
name: energy-data-ingest
description: Ingest free oil-market data for this framework, including EIA inventories, FRED Brent and WTI, CFTC COT, GDELT headlines, and optional freight CSVs. Use when adding or debugging data sources, API keys, or energy-snapshot.
---

# Energy data ingest

Read `docs/DATA_SOURCES.md`.

## Sources

- FRED CSV: `DCOILBRENTEU`, `DCOILWTICO` (no key required)
- EIA v2 stocks: needs `EIA_API_KEY`
- CFTC Socrata `72hh-3qpy`: no key
- GDELT DOC 2.0: no key, cache 30 minutes
- Freight: optional `data/external/freight.csv`

## Rules

- Cache pulls under `data/energy/cache/`
- Label missing or stale fields; do not fabricate values
- EIA stock units are often thousand barrels
- Tests parse fixtures only

```bash
python cli.py energy-snapshot --offline
python cli.py energy-snapshot --refresh
```
