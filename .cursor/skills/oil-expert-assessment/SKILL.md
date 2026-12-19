---
name: oil-expert-assessment
description: Produce or review an oil-market assessment from inventories, prices, freight proxies, and geopolitical news. Use when the user asks where Brent may go, whether scarcity is priced, or to run energy-assess / the oil expert agent.
---

# Oil expert assessment

Follow `docs/AGENTS.md` and `docs/RISK.md`.

## Workflow

1. Load a snapshot: `python cli.py energy-snapshot --offline` or live ingest.
2. Detect regime from prices, inventories, Brent-WTI, and shock headlines.
3. Assess pricing gap: did the last jump fully price physical scarcity? Phase 1 evidence is in `docs/EVENT_STUDY_2026_IRAN.md`. Confirm with Brent–WTI. Do not treat a US stock draw as Gulf scarcity.
4. Cite snapshot fields. Do not invent barrels, freight rates, or Dated Brent.
5. If evidence conflicts, set `pricing_gap=unclear` and `recommended_posture=flat`.
6. Never output an order. The router may veto; it may not upsize past risk caps.
7. A $3 Brent drop is not a long. If Brent–WTI still confirms, stay unclear and flat. If confirmation has faded, the rules path may fade.
8. After the horizon, score the call with `energy-paper-replay` and log misses in `energy-review`.
9. Do not treat a scored briefing as permission to send live size. Phase 4 still refuses energy live orders.

## Output fields

`bias`, `horizon_days`, `confidence`, `pricing_gap`, `recommended_posture`, `drivers`, `risks`, `invalidation`, `citations`, `summary`.

## Models

Use Strands with `ENERGY_LLM_PROVIDER` and the matching API key. If keys or Strands are missing, use the deterministic rules assessor.
