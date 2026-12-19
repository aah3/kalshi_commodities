# Roadmap: energy trading framework (2027)

Goal: build a research-first energy trading system that can run several
strategies, choose among them from data and regime, and execute on Kalshi
today and other venues later. Live size stays tiny until paper and costed
backtests show an edge after fees, spread, funding, and weekend gaps.

This is a development plan, not a promise of profit.

## Decisions already made

| Topic | Decision |
|---|---|
| Default venue | Kalshi cash-settled energy margin contracts |
| Execution wall | Strategies and agents return intents or assessments. They do not send orders. |
| Agent library | [Strands Agents](https://strandsagents.com/). Provider-agnostic, tool calling, OpenAI / Anthropic / Gemini / Bedrock / Ollama / LiteLLM. |
| Fallback | If Strands or API keys are missing, a deterministic oil assessment still runs from market data. |
| Data first | Free public APIs before paid freight or satellite data. |
| News / geopolitics | Treated as a pricing-gap problem: did the first jump fully price scarcity? |
| Live trading | Existing Kalshi gates stay in force: dry-run default, `--confirm-prod`, `KALSHI_ALLOW_PROD_ORDERS`, notional caps, kill-switch. |

## What success looks like in 12 months

1. A daily research packet: prices, curve or proxy, inventories, positioning, news, freight proxy, regime, oil-expert assessment.
2. At least two strategies with positive expectancy after costs on recorded data, split by quiet vs shock weeks.
3. Paper trading of the routed book for several months, including at least one geopolitical gap.
4. Tiny live Kalshi size only after paper slippage matches the fill model.
5. A second venue adapter sketched or live in paper, with the same strategy intents.

## Phase 0 — Foundation (done)

**Objective.** Make the framework real without disturbing the existing Kalshi CLI.

**Deliverables.**

- `energy/` package: venues, data connectors, regime features, strategy router, oil-expert agent
- Wiki in `docs/`
- Project skills in `.cursor/skills/`
- CLI: `venues`, `energy-snapshot`, `energy-assess`, `energy-route`
- Tests that never hit the network
- `.env.example` keys for EIA, FRED, and model providers

**Exit gate.** `pytest -q` passes. Offline snapshot and assessment run from fixtures.

**Status.** Done on `main`. CLI: `venues`, `energy-snapshot`, `energy-assess`, `energy-route`.

## Phase 1 — Data history and event study (done)

**Objective.** Collect enough history to test the Iran-war pricing-gap idea.

**Deliverables.**

- Scheduled ingest of FRED, EIA, CFTC, GDELT, and RSS into `data/energy/`
- Case-study notebook or report: after the 2026 Iran shock, did Brent under-price scarcity, and which public series confirmed the grind higher?
- Inventory surprise vs subsequent 1–5 day Brent returns
- News-intensity vs realized volatility

**Exit gate.** A written event study with timestamps, sources, and a list of features that actually led price.

**Status.** Done. Report: [`EVENT_STUDY_2026_IRAN.md`](EVENT_STUDY_2026_IRAN.md). CLI: `energy-ingest`, `energy-event-study`.

## Phase 2 — Costed strategy research (done)

**Objective.** Replace 1-minute z-score hope with slower, costed tests.

**Deliverables.**

- Daily / hourly momentum and carry overlays
- Brent–WTI sleeve with a structural-break halt
- Funding harvest only when expected payment clears a multiple of round-trip cost
- Walk-forward results vs flat and buy-and-hold, including Friday flatten and weekend gaps
- Shock regime: size haircut and confirmation-only entries

**Exit gate.** At least one sleeve beats baselines after costs in more than one regime. If none do, stay in research.

**Status.** Done. Report: [`COSTED_RESEARCH_PHASE2.md`](COSTED_RESEARCH_PHASE2.md). CLI: `energy-backtest`. No sleeve cleared the gate; stay in research. Quiet-week rebuild: [`EXPERT_QUIET_REBUILD.md`](EXPERT_QUIET_REBUILD.md).

## Phase 3 — Paper routed book (done)

**Objective.** Run the router in paper on live Kalshi data.

**Deliverables.**

- Daily oil-expert briefing stored with the snapshot
- Router chooses sleeve, horizon, and size haircut
- Paper P&L, implementation shortfall, and assessment calibration (did the expert's bias match the next 1–5 days?)
- Human review log: when the expert was wrong, and why

**Exit gate.** Paper process is stable. Assessment is scored. No live orders.

**Status.** Done. Report: [`PAPER_ROUTED_BOOK.md`](PAPER_ROUTED_BOOK.md). CLI: `energy-brief`, `energy-paper`, `energy-paper-replay`, `energy-review`. Process gate passed. Calibration is weak; stay in research. Expert rebuild: [`EXPERT_QUIET_REBUILD.md`](EXPERT_QUIET_REBUILD.md).

## Phase 4 — Tiny live Kalshi (weeks 18–26)

**Objective.** Prove execution, not scale.

**Deliverables.**

- Live only behind existing gates and $1 / $3 caps
- Compare live fills with paper
- Kill-switch drill
- Weekly risk report

**Exit gate.** Live slippage and halt behavior match the model. Drawdown stays inside the written limit.

**Status.** Machinery is in place. Report: [`TINY_LIVE_PHASE4.md`](TINY_LIVE_PHASE4.md). CLI: `energy-execute`, `energy-kill-drill`, `energy-risk-report`, `energy-phase4`. Halt drill passed. Paper fills matched the cost model. No live orders were sent. Research gates still block size; the live-slippage exit gate stays open. Follow-up free-data fixes: [`RESEARCH_FIXES.md`](RESEARCH_FIXES.md). Expert rebuild: [`EXPERT_QUIET_REBUILD.md`](EXPERT_QUIET_REBUILD.md).

## Phase 5 — Data upgrade decision (months 7–8)

**Objective.** Buy data only if free data is the binding constraint.

**Candidates if needed.** Baltic freight, Kpler / Vortexa flows, paid news wires, official ICE curve.

**Exit gate.** A written keep/buy decision with the P&L or risk problem the paid feed would solve.

## Phase 6 — Second venue (months 8–10)

**Objective.** Prove the venue abstraction.

**Deliverables.**

- Paper adapter for a futures broker (Interactive Brokers or equivalent)
- Symbol map: Brent / WTI / products
- Same strategy intents, venue-specific sizing and session calendars

**Exit gate.** Paper orders on venue 2 use the same router output as Kalshi.

## Phase 7 — Operate through 2027 (months 10–12)

**Objective.** Trade a small, reviewed book for the rest of the year.

**Deliverables.**

- Monthly strategy review
- Model bake-off: cheap model for news tagging, stronger model for the oil expert
- Tax, ops, and capital plan
- Size increase only after a written review

**Exit gate.** The book can be explained: which sleeve was on, why, what the expert said, and what risk was taken.

## Workstreams that run all year

| Workstream | Owner artifact |
|---|---|
| Market data quality | `docs/DATA_SOURCES.md`, ingest logs |
| Strategy evidence | costed backtests, paper reports |
| Geopolitical assessment | daily `energy-assess` output, calibration log |
| Risk | `docs/RISK.md`, kill-switch, Friday flatten |
| Venue expansion | `energy/venues/` |
| Agent quality | model registry, prompt versions, eval set |

## Explicit non-goals for year 1

- Physical cargoes, storage, or freight chartering
- Unattended large live size
- Letting an LLM send orders
- Treating a language-model price target as a fillable edge without a scored track record
