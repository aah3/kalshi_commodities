# Energy trading framework wiki

This directory is the operating manual for the venue-agnostic energy trading
framework that sits on top of the existing Kalshi margin CLI.

| Document | Contents |
|---|---|
| [ROADMAP.md](ROADMAP.md) | Year-long objectives, phases, deliverables, go/no-go gates |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Layers, packages, safety walls, data flow |
| [DATA_SOURCES.md](DATA_SOURCES.md) | Free and paid feeds: inventories, prices, COT, news, freight |
| [STRATEGIES.md](STRATEGIES.md) | Strategy catalog, horizons, regime routing |
| [AGENTS.md](AGENTS.md) | Oil-expert and news agents, models, Strands, evaluation |
| [VENUES.md](VENUES.md) | Venue abstraction; Kalshi is the default adapter |
| [RISK.md](RISK.md) | Shock playbook, sizing, kill conditions, what agents may not do |
| [EVENT_STUDY_2026_IRAN.md](EVENT_STUDY_2026_IRAN.md) | Phase 1 Iran-war pricing-gap study, sources, and leading features |

Start with the roadmap, then architecture. Implementation lives in `energy/`.
The original Kalshi CLI, recorder, and research runners remain the execution
and recording path until a second venue is added.
