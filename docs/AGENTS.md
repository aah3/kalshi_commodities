# Agents

Agents interpret data. They do not trade.

## Oil expert

`energy.agents.oil_expert` produces an `OilAssessment`:

- `bias`: bullish / bearish / neutral
- `horizon`: days
- `confidence`: 0–1
- `pricing_gap`: underpriced_scarcity / fully_priced / overpriced_premium / unclear
- `drivers`, `risks`, `invalidation`
- `recommended_posture`: flat / long_prompt / fade_premium / relative_value
- `citations`: snapshot fields and headline URLs

The pricing-gap field is the Iran-war lesson: a jump can be real and still
incomplete if Brent–WTI keeps widening. US crude stocks did not confirm that
shock. A quiet tape without Brent–WTI confirmation stays flat.

## News analyst

Tags headlines into supply, demand, policy, freight, inventory, and noise.
Output feeds the expert. It does not output a price target.

## Models

Set `ENERGY_LLM_PROVIDER` and `ENERGY_LLM_MODEL`. Keys:

| Provider | Env |
|---|---|
| OpenAI | `OPENAI_API_KEY` |
| Anthropic | `ANTHROPIC_API_KEY` |
| Gemini | `GEMINI_API_KEY` |
| Bedrock | AWS creds or `AWS_BEARER_TOKEN_BEDROCK` |
| Ollama | local, no key |
| LiteLLM | `LITELLM_API_KEY` plus proxy settings |

Install:

```bash
pip install 'strands-agents[openai]'
# or strands-agents[anthropic], [gemini], [ollama], [litellm]
```

If Strands or the key is missing, the expert uses the deterministic assessor
in `energy/agents/rules.py`. That keeps CLI and tests working.

## Evaluation

Keep a scored log:

- assessment timestamp
- bias and pricing_gap
- Brent return over 1 and 5 sessions
- whether invalidation hit

A fluent paragraph with no track record is not an edge.

Phase 3 stores the daily briefing and scores 1-session and 5-session hits.
See [`PAPER_ROUTED_BOOK.md`](PAPER_ROUTED_BOOK.md).

Phase 4 still refuses live size while that track record is weak. See
[`TINY_LIVE_PHASE4.md`](TINY_LIVE_PHASE4.md).

## Hard rules

- No order tools
- No secret values in prompts or logs
- Cite snapshot fields
- If inventories, prices, and news disagree, say `unclear` and recommend `flat`
