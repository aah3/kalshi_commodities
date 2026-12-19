# Risk

Oil is a gap market. Survival is the first edge.

## Caps

Keep the existing Kalshi live caps until a written review:

- dry-run by default
- production sends need `--confirm-prod` and `KALSHI_ALLOW_PROD_ORDERS=1`
- per-order, open-notional, and contract caps
- kill-switch sentinel blocks new exposure

The router size haircut sits on top of those caps. It never loosens them.

Phase 4 energy intents clip to those same caps. Research size in the paper
book does not become live size. Phase 2 and Phase 3 results still block
energy live sends. See [`TINY_LIVE_PHASE4.md`](TINY_LIVE_PHASE4.md).

## Shock playbook

1. Quiet: normal research size, still small.
2. First headline: halt new entries until the book rebuilds.
3. Confirmation: freight, exports, inventories, or official flows must agree.
4. Crowded spike: scale out; do not add because a model is excited.
5. Unwind: fade only with a hard invalidation.

Never hold a short through an unresolved transit threat. Never average down a
geopolitical loser. Friday flatten stays on.

## Agent risk

An LLM can be confidently wrong. Mitigations:

- deterministic assessment always available
- expert can veto, not upsize
- `unclear` maps to `flat`
- scored track record before any live use of the expert

## Missing data

If EIA, FRED, or news fails, mark the field missing. Do not fill with a
stale number older than the configured max age without labeling it stale.
Stale core prices force `flat`.
