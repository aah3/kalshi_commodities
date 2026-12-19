# Strategies

The framework can hold several sleeves. The router turns on at most one
directional sleeve and one relative-value sleeve until evidence supports more.

## Catalog

| Sleeve | Edge | Horizon | Data | Default venue expression |
|---|---|---|---|---|
| `flat` | Survival | Any | None | No position |
| `funding_carry` | Kalshi funding vs costs | Hours | Funding estimate | Existing `funding_carry` |
| `brent_wti_spread` | Atlantic arb / US exports | Hours to weeks | Both Kalshi legs | Existing spread |
| `slow_momentum` | Shock under-reaction | Days to weeks | Daily Brent | Kalshi Brent, later ICE |
| `curve_carry` | Roll premium | Days to weeks | Curve slope | Needs curve proxy or paid curve |
| `inventory_surprise` | EIA vs recent trend | 1–5 days | EIA weekly | Small, event-timed |
| `shock_overlay` | Gap risk | Event | News, vol, freight proxy | Haircut or flatten |

Existing 1-minute `commodity_zscore` stays available for research. It is not
the default routed sleeve.

## Router rules (Phase 0)

1. If data are stale or the session is closed: `flat`.
2. If shock regime: cut size, disable fade trades, allow slow momentum only after confirmation.
3. If Brent–WTI is stretched and both legs are live: prefer `brent_wti_spread`.
4. Else if daily momentum and curve/inventory agree: `slow_momentum`.
5. Else if funding edge clears costs: `funding_carry`.
6. Else: `flat`.

The oil-expert assessment can veto a sleeve. It cannot increase size above
the risk cap.

## Horizons

| Horizon | Typical hold | What must be true |
|---|---|---|
| Intraday | Minutes to hours | Edge > fees + spread. Rare on this venue. |
| Swing | 1–10 days | Inventory, curve, or confirmed shock |
| Position | Weeks | Carry or persistent geopolitical scarcity |

## Evaluation

Score expectancy after costs, max drawdown, worst weekend gap, turnover, and
results split by quiet vs shock. A sleeve that only made money by being long
oil in a war year is beta.

Phase 2 results are in [`COSTED_RESEARCH_PHASE2.md`](COSTED_RESEARCH_PHASE2.md).
No sleeve cleared the costed gate. Stay in research.
