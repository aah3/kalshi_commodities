---
name: energy-framework
description: Develop the venue-agnostic energy trading framework in this repo. Use when adding data connectors, venues, strategy routing, CLI energy commands, or when the user mentions the energy framework, Kalshi commodities roadmap, or docs/ROADMAP.md.
---

# Energy framework

Read `docs/ARCHITECTURE.md` and `docs/ROADMAP.md` first.

## Rules

- Kalshi is the default venue. New venues implement `energy.venues.base.Venue`.
- Strategies and agents never import `margin.trading` and never send orders.
- Keep existing Kalshi CLI commands working.
- Tests must not hit the network. Use `tests/fixtures/energy/`.
- Money and Kalshi sizes stay `Decimal` in execution code.

## Commands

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
pytest -q
```

## Where code lives

- `energy/data/` free API connectors and history ingest
- `energy/research/` event studies and costed backtests
- `energy/features/regime.py` regime; Brent–WTI confirms, US stocks do not
- `energy/agents/` oil expert
- `energy/strategies/router.py` sleeve selection; quiet weeks without Brent–WTI stay flat
- `energy/paper/` briefing, paper book, calibration, review log
- `energy/execution/` dry-run intents, gates, fill compare, kill drill, risk report
- `energy/venues/` adapters
