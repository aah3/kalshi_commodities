# Architecture

The existing repo is a Kalshi margin CLI. The new `energy/` package is the
framework around it: data, regime, agents, strategy routing, and venue
adapters. Kalshi remains the default venue.

```
 free APIs / Kalshi recorder
            |
            v
     energy.data.snapshot     prices, inventories, COT, news, freight proxy
            |
            v
     energy.features.regime   quiet / tight / shock from Brent-WTI and shock prints
            |
            +--> energy.agents.oil_expert    assessment only, never orders
            |
            v
     energy.strategies.router  choose sleeve, horizon, size haircut
            |
            v
     energy.venues.*           Kalshi today; paper venue for tests
            |
            v
     existing research / paper / gated live runners
```

## Packages

| Path | Role |
|---|---|
| `energy/settings.py` | Framework env: venue, cache dir, API keys, model provider |
| `energy/venues/` | Venue protocol and adapters |
| `energy/data/` | HTTP cache, source connectors, history ingest |
| `energy/research/` | Event studies and costed sleeve backtests |
| `energy/features/` | Regime and inventory features |
| `energy/agents/` | Model registry, news tagger, oil expert |
| `energy/strategies/` | Catalog and router |
| `energy/paper/` | Daily briefing, paper book, calibration, review log |
| `energy/execution/` | Dry-run intents, live gates, fill compare, kill drill, risk report |
| `energy/commands.py` | CLI handlers |
| `research/` | Existing Kalshi backtest / paper / live runners |
| `margin/` | Existing Kalshi REST / WS / orders |

## Safety walls

1. Agents write assessments. They do not import `margin.trading`.
2. The router writes a recommendation. It does not send orders.
3. Paper and research still never import live order placement.
4. Live Kalshi orders still need the Phase 4 gates. Research results from Phase 2 and Phase 3 still block energy live size.
5. Missing data reduces size or forces `flat`. It does not invent inventories or freight.

## Default runtime

```bash
python cli.py venues
python cli.py energy-snapshot --offline
python cli.py energy-assess --offline
python cli.py energy-route --offline
python cli.py energy-ingest
python cli.py energy-event-study --offline
python cli.py energy-backtest --offline
python cli.py energy-brief --offline --no-llm
python cli.py energy-paper-replay --offline
python cli.py energy-phase4 --offline
```

`--offline` uses fixtures or the local cache. Live ingest needs network and,
for EIA, `EIA_API_KEY`.

## Why Strands

Strands keeps one agent loop while models change with API keys. That matches
the requirement to use different models. A cheaper model can tag headlines; a
stronger model can write the oil assessment. If a later bake-off shows
Pydantic AI or a thin in-house loop is better, the assessment schema stays
the same and only `energy/agents/models.py` changes.

## What is not abstracted yet

The live Kalshi runner still speaks Kalshi tickers and API contracts. Phase 0
adds the venue protocol and a Kalshi adapter for discovery and quotes. Phase 4
plans dry-run intents from the router and clips them to the $1 / $3 caps. The
adapter still does not send orders. Live energy size stays blocked until
paper evidence and calibration clear.
