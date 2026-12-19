# Kalshi Commodities (Margin Futures)

Python 3.12 CLI for Kalshi **cash-settled margin futures**, starting with energy.
This is a new codebase in `aah3/kalshi_commodities`. It does **not** import or
modify the sports/event-contract bot in [`aah3/kalshi_bot`](https://github.com/aah3/kalshi_bot).

The repo is also the start of a venue-agnostic **energy trading framework**.
Kalshi is the default venue. Roadmap, data sources, agents, and risk live in
[`docs/`](docs/README.md). Framework commands never send orders:

```bash
python cli.py venues
python cli.py energy-snapshot --offline
python cli.py energy-assess --offline --no-llm
python cli.py energy-route --offline --no-llm
python cli.py energy-ingest
python cli.py energy-event-study --offline
python cli.py energy-backtest --offline
python cli.py energy-brief --offline --no-llm
python cli.py energy-paper-replay --offline
python cli.py energy-phase4 --offline
```

**Layout:** flat package at the repository root (same style as `kalshi_bot`:
`config.py`, `credentials/`, `execution/`, …). Auth/logging helpers were copied
from `kalshi_bot` and retargeted at this project's `config.py`. Databases default
to `margin_demo.db` / `margin_prod.db` — never `kalshi_bot_*.db`.

## Scope

| Phase | Status | Contents |
|---|---|---|
| 0 | Done | Scaffold, credentials (RSA-PSS), rate limiter, logger, kill-switch sentinel |
| 1 | Done | Read-only market facts (`/margin/enabled`, `/margin/markets/{ticker}`) |
| 2 | Done | Order book, funding, margin balance/positions/risk, read-only WebSocket watch |
| 3 | Done | Decimal sizing, tick rounding, pretrade risk checks, **dry-run** order builder |
| 4 | Done | Order place/cancel/list/fills/reconcile with layered safety gates (no strategy) |
| data | Done | Read-only JSONL recorder (WS book/ticker, trades, funding, snapshots) |
| 5 | Done | Research backtest + paper trading (strategies **cannot** send real orders) |
| 6 | Done | Brent–WTI notional-neutral spread (research/paper only) |
| run | Done | Long-running paper runner; live mode only behind Phase 4 gates |
| framework | Phase 4 | Paper routed book plus gated dry-run intents, kill drill, and risk report |

**Default for writes is dry-run.** `run` defaults to **paper** (never sends).
Live `run --mode live` needs `--confirm-prod` and `KALSHI_ALLOW_PROD_ORDERS=1`
in addition to the Phase 4 notional caps and kill-switch. `--send` on `place`
does not enable the runner. Paper / research paths never import `margin.trading`.

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # fill KALSHI_DEMO_* / KALSHI_PROD_* keys
```

```bash
python -c "import config"   # prints env, margin REST base, credential source
```

## CLI

```bash
# Phase 1 — contract facts
python cli.py markets

# Phase 2 — book / account / watch
python cli.py book KXWTIFUTURE
python cli.py account
python cli.py watch KXWTIFUTURE

# Phase 3 — size / dry-run builder
python cli.py size KXWTIFUTURE --quantity 1
python cli.py dry-run KXWTIFUTURE --side buy --quantity 1 --price 0.50

# Phase 4 — order lifecycle (dry-run by default)
python cli.py place KXWTIFUTURE --side buy --quantity 1 --price 0.50
python cli.py place KXWTIFUTURE --side buy --quantity 1 --price 0.50 --send
python cli.py cancel ORDER_ID
python cli.py cancel ORDER_ID --send
python cli.py cancel-all KXWTIFUTURE
python cli.py cancel-all KXWTIFUTURE --send
python cli.py get-order ORDER_ID
python cli.py orders --ticker KXWTIFUTURE --resting
python cli.py fills --ticker KXWTIFUTURE
python cli.py reconcile --ticker KXWTIFUTURE

# Market-data recorder (read-only; unsuffixed energy tickers need production)
export KALSHI_ENV=production
python cli.py record --duration 60
python cli.py record --tickers KXWTIFUTURE KXBRENTFUTURE --duration 300
python cli.py backfill-funding --days 30

# Phase 5/6 — research backtest / paper / validate (NEVER sends orders)
python cli.py backtest --strategy funding_carry --ticker KXWTIFUTURE \
  --data-dir tests/fixtures/backtest_sparse
python cli.py backtest --strategy brent_wti_spread --data-dir tests/fixtures/backtest_sparse \
  --base-notional 10 --hedge-ratio 1.0
python cli.py validate-research --data-dir tests/fixtures/backtest_sparse
python cli.py paper --strategy funding_carry --ticker KXWTIFUTURE --duration 120
python cli.py paper --strategy brent_wti_spread --duration 120 --base-notional 10 \
  --take-profit-pct 3 --stop-loss-pct 5
# Brent momentum. Stop 5% and take-profit 3% of the entry mark.
python cli.py paper --strategy commodity_zscore --ticker KXBRENTFUTURE --momentum \
  --stop-loss-pct 5 --take-profit-pct 3

# Continuous paper runner (resumes from state; never sends)
python cli.py run --strategy funding_carry --mode paper --ticker KXWTIFUTURE
python cli.py run --strategy commodity_zscore --mode paper --ticker KXBRENTFUTURE \
  --momentum --stop-loss-pct 5 --take-profit-pct 3
python cli.py status
```

Order commands live in `margin/order_cli.py`; recorder in `recording/`; research in
`research/` (wired from `cli.py` with minimal edits).

Unknown tickers are detected via `GET /margin/markets/{ticker}` **404**.
All sizes and prices use `Decimal`.

## Safety model (Phase 4)

| Gate | Behavior |
|---|---|
| Default | Dry-run only — builds/prints payload, **no** POST/DELETE |
| `--send` | Required for any real create/cancel |
| Production | Also requires `--confirm-prod` **and** `KALSHI_ALLOW_PROD_ORDERS=1` |
| Caps | `KALSHI_MAX_NOTIONAL_PER_ORDER_USD` (default `1.00`), `KALSHI_MAX_TOTAL_OPEN_NOTIONAL_USD` (default `3.00`), `KALSHI_MAX_POSITION_ABS_CONTRACTS` (default `3`) |
| Kill-switch | Sentinel file blocks **new** orders; `cancel` / `cancel-all` still allowed |
| Rate limit | Create/cancel use the WRITE token bucket |
| Idempotency | UUID `client_order_id`; on timeout/409 look up by `client_order_id` before any retry (place never auto-retries) |
| Logging | Structured JSONL for every order action; never logs secrets |

## Demo vs production energy tickers

**Demo REST does not list the unsuffixed prod energy tickers.** Probed
`GET /margin/markets` on demo (2026-12-15 America/New_York, public, 321 markets):

| Product | Production ticker | Demo ticker |
|---|---|---|
| WTI | `KXWTIFUTURE` | `KXWTIFUTURE1` |
| Brent | `KXBRENTFUTURE` | `KXBRENTFUTURE1` |
| Henry Hub | `KXHHGASFUTURE` | `KXHHGASFUTURE1` |
| RBOB | `KXRBOBFUTURE` | `KXRBOBFUTURE1` |
| Diesel | `KXDIESELFUTURE` | `KXDIESELFUTURE1` |

`GET /margin/markets/KXWTIFUTURE` → **404** on demo; `…/KXWTIFUTURE1` → **200**.
Demo also lists many equity/crypto `*PERP*` markets and `KXTTFFUTURE1`. Use the
`*FUTURE1` names when exercising demo; keep `ENERGY_TICKERS` as the prod set.

## Contract size vs reporting size (important)

Kalshi order entry uses **API contracts**:

```
underlying_units = api_contracts × underlying_multiplier × contract_size
price_per_api_contract ≈ underlying_index × underlying_multiplier × contract_size
```

Prod WTI probe: `contract_size=0.010000`, `reporting_contract_size=100.000000`,
`minimum_quantity=1.00`, `fractional_trading_enabled=false`.

| Concept | WTI value | Meaning |
|---|---|---|
| API `contract_size` | 0.01 | 1 API contract = 0.01 barrel |
| `reporting_contract_size` | 100 | CFTC/reporting “whole” contract = 100 barrels |
| `minimum_quantity` | 1.00 | Smallest order = 1 API contract = 0.01 barrel (~$0.77 at ~$77/bbl) |

## Endpoint shape assumptions (Phase 4)

Documented against [Kalshi margin REST](https://docs.kalshi.com/margin):

| Action | Method / path | Notes |
|---|---|---|
| Create | `POST /margin/orders` | Body: `client_order_id`, `side` (`bid`\|`ask`), `count`, `price`, `time_in_force`, `self_trade_prevention_type`, `ticker`; 201 returns `order_id`, `fill_count`, `remaining_count`, … |
| Cancel | `DELETE /margin/orders/{order_id}` | Optional `subaccount` query; 200 returns `order_id`, `reduced_by`, `client_order_id` |
| Get one | `GET /margin/orders/{order_id}` | Response may wrap `{ "order": {…} }` — client unwraps |
| List | `GET /margin/orders` | `{ "orders": […], "cursor" }`; query `ticker`, `limit`, `cursor`. Docs mark `status` as **deprecated**; we try `status=resting` then fall back to `remaining_count > 0` |
| Fills | `GET /margin/fills` | `{ "fills": […], "cursor" }`; no ticker query in docs — client filters by `ticker` field |
| Markets list | `GET /margin/markets` | Public list used to document demo tickers |

## Safe live test plan (production, ~$9 margin cash)

Unit tests are **mocked only** — they never hit the network or send orders.
The following can only be verified live (session open, prod keys, behind gates):

```bash
export KALSHI_ENV=production
# 1) Dry-run first (no --send)
python cli.py place KXWTIFUTURE --side buy --quantity 1 --price 0.50

# 2) One far-from-market 1-contract limit (~$0.50 notional; post-only default)
#    Requires all three: --send, --confirm-prod, env allow
export KALSHI_ALLOW_PROD_ORDERS=1
python cli.py place KXWTIFUTURE --side buy --quantity 1 --price 0.50 \
  --send --confirm-prod

# 3) Confirm resting, then cancel
python cli.py orders --ticker KXWTIFUTURE --resting
python cli.py cancel ORDER_ID --send --confirm-prod

# 4) Reconcile
python cli.py reconcile --ticker KXWTIFUTURE

# 5) Unset prod allow when done
unset KALSHI_ALLOW_PROD_ORDERS
```

Choose a limit **well below** the bid so it rests (post-only). Do not use marketable
prices with ~$9 cash. Prefer cancel immediately after confirming the order id.

## Phase 3–4 modules

| Module | Role |
|---|---|
| `margin/sizing.py` | Underlying / notional → API contracts |
| `margin/pricing.py` | Tick rounding (bid↓ / ask↑) |
| `margin/risk_checks.py` | Market open, margin-cash estimate, liquidation distance |
| `margin/orders.py` | Dry-run create-order payload builder |
| `margin/safety.py` | Send gates, caps, kill-switch |
| `margin/trading.py` | Place / cancel / reconcile orchestration |
| `margin/order_cli.py` | CLI subcommands for order lifecycle |

## Market-data recorder

Read-only persistence for later backtesting / paper trading. **No orders, no strategy.**

| Piece | Role |
|---|---|
| `recording/recorder.py` | WS book/ticker (Phase 2 client + reconnect), trades poll, REST snapshots |
| `recording/storage.py` | Append-only JSONL, daily rotation by **America/New_York** date |
| `recording/reader.py` | Replay records in time order (`source_ts_ms` then `ts_ms`) |
| `margin/market_data.py` | Historical funding, premium_index, trades, fee_tiers helpers |

Default data dirs: `data/demo` / `data/prod` (`KALSHI_DATA_DIR` / `KALSHI_*_DATA_DIR`).
`*.jsonl` is gitignored. Each record has `schema_version`, `record_type`, `ts_ms`,
`ts_utc`, `ts_et`, optional `ticker` / `source_ts_ms`, and a `payload` with API
numerics preserved as **strings**.

Session: Sunday 6:00 p.m. ET – Friday 5:00 p.m. ET. Closed periods are logged and
are **not** treated as errors. Clock skew uses the existing CredentialManager HTTP
`Date` offset. Graceful shutdown on SIGINT/SIGTERM; disk usage is logged periodically.

### Auth matrix (prod probes)

| Endpoint | Auth |
|---|---|
| `GET /margin/markets/{ticker}`, orderbook, funding estimate/historical, premium_index, trades, risk_parameters | Public |
| `GET /margin/fee_tiers` | **Auth required** (401 without keys) |
| `GET /margin/funding_history` (account payments) | **Auth required** |
| `fee_schedule` / `fees` | 404 (not found) |

### Replay helper

```python
from recording import iter_records
for rec in iter_records("data/prod", tickers=["KXWTIFUTURE"], record_types=["trade", "ws_book"]):
    print(rec["ts_ms"], rec["record_type"], rec["payload"])
```

## Phase 5 — backtest & paper (research only)

| Piece | Role |
|---|---|
| `research/engine.py` | Event-driven JSONL replay via `recording.reader` |
| `research/fees.py` | Fee schedule: recorded `fee_tiers` → REST → SCM tier-0 defaults; source documented |
| `research/fill_model.py` | Walk-the-book fills; maker vs taker from aggressiveness |
| `research/funding.py` | Funding accrual with $0.0001 truncation; mark≤0 → payment 0 |
| `research/margin_model.py` | IM / liq buffer from `risk_parameters` + Phase 3 `liquidation_distance` |
| `research/account.py` | Simulated cash/position, MTM, funding, margin gates |
| `research/metrics.py` | Max DD (on account), optional Sharpe from equity curve |
| `research/validate.py` | `validate-research` harness (carry vs baselines, sparse/weekend) |
| `research/paper.py` | Live WS paper broker — **never** imports `margin.trading`; `place_order`/`send` forbidden |
| `research/strategies/funding_carry.py` | WTI/Brent funding carry + Friday flatten overlay |
| `research/strategies/brent_wti_spread.py` | Brent–WTI notional-neutral spread (mean-reversion / momentum) |
| `research/strategies/commodity_zscore.py` | Single-commodity own-price z-score (mean-reversion / momentum) |
| `research/multi_engine.py` | Multi-ticker JSONL replay; per-leg fills + portfolio P&L |
| `research/hedge.py` | Notional-neutral sizing via Phase 3 `margin.sizing` |
| `research/portfolio.py` | Shared-cash multi-leg sim account + spread risk gates |
| `research/strategies/baselines.py` | `flat` and `buy_and_hold` for comparison |

**Hard rule:** strategy / paper code returns target positions and simulates fills.
It must not POST orders. Paper builds Phase 3 dry-run payloads for logging only and
installs runtime guards that raise if `create_order` / `cancel_order` are touched.
Multi-leg paper is kill-switch aware (flattens both legs when the sentinel is active).

### Assumptions & remaining limits

- **Fees:** priority CLI override → recorded `fee_tiers` JSONL → authenticated REST →
  Energy SCM tier-0 defaults (taker **0.0080%** / maker **0.0040%** of notional).
  Account-effective tier is **VERIFY LIVE**. Walk-the-book fills are **taker** unless
  `use_maker=True` (passive research mode).
- **Funding:** `cash_delta = -position × trunc_0.0001(rate × mark)`; positive rate → longs pay.
  Mark ≤ 0 (HH edge) forces payment 0. Remaining unknowns: estimate `mark_price` vs
  payment funding mark; dollar-unit cap path vs rate path (`FUNDING_ASSUMPTIONS`).
- **Margin/liq:** uses recorded `risk_parameters` + optional `leverage_estimate`;
  Phase 3 `liquidation_distance` for buffer %. Still **not** a full SPAN engine;
  two-leg offsets and exact IM vs `/margin/risk` are **VERIFY LIVE**
  (`MARGIN_ASSUMPTIONS`). HH mark = 0 → liq % undefined; IM uses `|mark|`.
- Fills: missing depth → mid ± `default_half_spread`.
- Recorded history may be short — engine tolerates sparse/empty windows and weekend gaps;
  use `tests/fixtures/backtest_sparse` or `backfill-funding` / `data/prod`.
- Friday flatten (default 30 minutes before 17:00 ET) and session-closed flatten are overlays.
- Research never sends real orders.

### Phase 6 — Brent / WTI spread

Notional-neutral two-leg book (`KXBRENTFUTURE` vs `KXWTIFUTURE`). At most one
spread is open. Both legs are sent together, and the next entry waits until
the book is flat.

- Signal: z-score of the **1-minute** underlying $/bbl spread `U_brent − U_wti`
  (or ratio with `use_ratio`). Lookback is in minute bars (default 20). Ticks
  inside the current minute only replace that bar's close.
- Default **mean-reversion** fades when `|z| >= z_enter` (default 2): short the
  rich leg, long the cheap leg. `--momentum` uses the same threshold and the
  opposite side.
- `|z|` falling under 0.5 does **not** exit. The position is held for a
  take-profit (default **3%** of entry spread notional), a stop-loss (default
  **5%**), or the Friday flatten. Spread notional is
  `|Q_brent × mark_brent| + |Q_wti × mark_wti|` at entry. Unrealized spread
  PnL is the sum of both legs' `qty × (mark − entry)`.
- `--take-profit-pct` / `--stop-loss-pct` override those percents (`3` means
  3%). `--take-profit` / `--stop-loss` are dollars of spread PnL and win when
  both are set. No re-entry on the same 1-minute bar that just entered or exited.
- Sizing: Phase 3 `size_from_notional`; `Q_wti` matched so
  `|Q_b × mark_b| ≈ |Q_w × mark_w| × hedge_ratio` (default **hedge_ratio=1.0**).
- Friday flatten / weekend session-closed overlay applies to **both** legs.
- Risk: `max_notional_per_leg`, `max_notional_total`, `max_leg_imbalance_notional`,
  min liq buffer; **gross IM summed per-leg** — two-leg exchange offsets are
  **UNVERIFIED LIVE** (`assume_im_offsets=False`).
- Missing one-leg marks: no new entries; notes recorded; engine does not crash.
- `cli.py status` prints side, each leg's cost basis (entry fill) and last
  price (mark), entry spread, entry z, current z, unrealized spread PnL, and
  the locked take-profit and stop-loss. Cost basis is blank when that leg is
  flat; the last price still prints.

```bash
python cli.py run --strategy brent_wti_spread --mode paper \
  --base-notional 10 --hedge-ratio 1.0 \
  --take-profit-pct 3 --stop-loss-pct 5

python cli.py run --strategy brent_wti_spread --mode paper \
  --base-notional 10 --hedge-ratio 1.0 --momentum \
  --take-profit-pct 3 --stop-loss-pct 5

python cli.py backtest --strategy brent_wti_spread \
  --data-dir tests/fixtures/backtest_sparse \
  --base-notional 10 --hedge-ratio 1.0 --lookback 20 --z-enter 2 \
  --take-profit-pct 3 --stop-loss-pct 5
```

### Single-commodity momentum / mean-reversion

`commodity_zscore` trades one energy contract's own API price (not the Brent–WTI
pair). Tickers: `KXWTIFUTURE`, `KXBRENTFUTURE`, `KXHHGASFUTURE`, `KXRBOBFUTURE`,
`KXDIESELFUTURE`. Any other name is rejected before the network call. A listed
name the host does not offer still fails on the existing
`GET /margin/markets/{ticker}` 404 (demo does not list these contracts).

Default mode is **mean-reversion** (fade the price z-score). `--momentum` follows
it. The z-score uses 1-minute marks (last mark in each minute). `--lookback` is
that many bars (default 20). An open position is held until take-profit,
stop-loss, halt, or the Friday 17:00 ET flatten (30 minutes). z does not flip
the side and does not flatten. The next entry waits until the book is flat,
and does not re-enter on the same 1-minute bar that just entered or exited.
`--signal-exit` is accepted and does not flatten.

Exit distances lock at entry in **dollars per API contract** (the Kalshi price:
WTI near $77/bbl is about `0.77`, so `0.01` is $0.01 of API price). Each side
uses the first rule that applies:

1. `--take-profit` / `--stop-loss` dollars, unchanged. If you also pass the
   percent flag, the dollar value wins and that is logged once.
2. `--take-profit-pct` / `--stop-loss-pct`, percent of the entry mark.
   `3` means 3% and `5` means 5%: `dollars = (pct / 100) × entry mark`.
3. Otherwise, realized vol of **one-minute mark returns** (not the last 10
   tick changes). `C_t` is the last mark in each minute:

```
r_t = (C_t − C_{t−1}) / C_{t−1}
σ_r = population stdev of the last --vol-lookback returns (default 60; divide by N)
σ   = σ_r × |entry mark|          # dollars per API contract
stop        = --stop-vol-mult × σ         # default 1
take-profit = --take-profit-vol-mult × σ  # default 2
```

If a vol level is smaller than one tick (`0.0001` unless a snapshot says
otherwise) or a round-trip taker fee (`2 × taker fee rate × |entry mark|`,
default rate 0.008%), it is raised to `max(tick, round-trip fee)` and the
floor is logged. The strategy refuses to open only when a vol side does not
yet have enough one-minute bars. Levels are logged once at entry (source
`pct`, `dollar`, or `vol`; the percent if that source was used; the dollar
level; units), not on every book update.

Paper is the default. `run --mode live` is allowed for this strategy behind the
same gates as the other runners: `--confirm-prod` and `KALSHI_ALLOW_PROD_ORDERS=1`.
State defaults to `DATA_DIR/runner/commodity_zscore/<TICKER>` so a restart
restores side, entry, z, take-profit, stop-loss, history, and bar buckets.

```bash
python cli.py paper --strategy commodity_zscore --ticker KXBRENTFUTURE --momentum \
  --stop-loss-pct 5 --take-profit-pct 3

python cli.py run --strategy commodity_zscore --mode paper --ticker KXBRENTFUTURE \
  --momentum --stop-loss-pct 5 --take-profit-pct 3
```

Tiny live Brent momentum (one API contract). Paper stays the default if you
omit `--mode live`. Unset `KALSHI_ALLOW_PROD_ORDERS` when finished:

```bash
export KALSHI_ENV=production
export KALSHI_ALLOW_PROD_ORDERS=1
export KALSHI_MAX_NOTIONAL_PER_ORDER_USD=1
export KALSHI_MAX_POSITION_ABS_CONTRACTS=1

python cli.py run --strategy commodity_zscore --mode live --ticker KXBRENTFUTURE \
  --momentum --target-contracts 1 --stop-loss-pct 5 --take-profit-pct 3 \
  --confirm-prod --cancel-on-exit
```

At an entry mark of `0.80`, that is a `$0.040` stop and a `$0.024` take-profit
per API contract. Dollar flags replace those percents when you pass both.

### Production paper runner

Continuous process for `funding_carry`, `brent_wti_spread`, and
`commodity_zscore`. Paper is the default and never sends. Live is gated.
The runner reconnects the margin WebSocket, flattens in the last
30 minutes before Friday 17:00 ET,
idles when the session is closed (weekend), and writes `state.json` / `status.json`
so a restart resumes paper positions and cash, and live strategy exits
(side, entry, z, TP/SL, history, bar buckets). SIGINT/SIGTERM flatten an open
position unless `--no-flatten-on-exit`. Live `--cancel-on-exit` cancels resting
orders on shutdown. The kill-switch blocks new exposure; flatten still
runs on paper. Paper never imports `margin.trading`.

```bash
export KALSHI_ENV=production
python cli.py run --strategy funding_carry --mode paper --ticker KXWTIFUTURE \
  --target-contracts 10 --state-dir data/prod/runner
python cli.py run --strategy brent_wti_spread --mode paper \
  --base-notional 10 --hedge-ratio 1.0 \
  --take-profit-pct 3 --stop-loss-pct 5 \
  --state-dir data/prod/runner
python cli.py run --strategy brent_wti_spread --mode paper --momentum \
  --base-notional 10 --hedge-ratio 1.0 \
  --take-profit-pct 3 --stop-loss-pct 5 \
  --state-dir data/prod/runner-brent-momentum
python cli.py status --state-dir data/prod/runner
# commodity_zscore status also prints side, cost basis, last price, per-contract P&L, account P&L versus starting cash, z at entry, current z, and locked take-profit and stop-loss (percent when set).
```

### Gated live mode (off by default)

`run --mode live` is refused unless **all** of these are present: `--mode live`,
`--confirm-prod`, and `KALSHI_ALLOW_PROD_ORDERS=1`. Phase 4 then still applies the
kill-switch and notional caps (defaults: $1 per order, $3 open notional, 3
contracts). Live orders are post-only limits at the touch. Unfilled exits retry
post-only, then cross only to the opposite touch (still a limit, not a market
order). Pass `--cancel-on-exit` so SIGINT cancels resting orders. SIGINT/SIGTERM
flatten an open live position unless `--no-flatten-on-exit`. `--send` on `place`
does not turn the runner on.

Tiny first live test (you must opt in). A far non-marketable limit uses one-shot
`place`. The strategy runner works the strategy target and the caps refuse
anything larger:

```bash
export KALSHI_ENV=production
export KALSHI_ALLOW_PROD_ORDERS=1
export KALSHI_MAX_NOTIONAL_PER_ORDER_USD=1
export KALSHI_MAX_POSITION_ABS_CONTRACTS=1

python cli.py place KXWTIFUTURE --side buy --quantity 1 --price 0.01 \
  --send --confirm-prod

python cli.py run --strategy funding_carry --mode live --ticker KXWTIFUTURE \
  --confirm-prod --target-contracts 1 --cancel-on-exit

python cli.py run --strategy commodity_zscore --mode live --ticker KXBRENTFUTURE \
  --momentum --target-contracts 1 --stop-loss-pct 5 --take-profit-pct 3 \
  --confirm-prod --cancel-on-exit
```

Unset `KALSHI_ALLOW_PROD_ORDERS` when finished. Two-leg live IM offsets are
**unverified** — the runner does not assume margin credit between Brent and WTI.

### Fixture backtest / validation

```bash
python cli.py backtest --strategy funding_carry --ticker KXWTIFUTURE \
  --data-dir tests/fixtures/backtest_sparse --starting-cash 1000

python cli.py validate-research --data-dir tests/fixtures/backtest_sparse

# With recorded prod data (after record / backfill-funding)
python cli.py validate-research --data-dir data/prod

# Optional read-only live risk cross-check (needs keys; never places orders)
python cli.py validate-research --data-dir data/prod --live-risk-check
```

## Hosts

| | Demo | Production |
|---|---|---|
| REST | `https://external-api.demo.kalshi.co/trade-api/v2/margin/` | `https://external-api.kalshi.com/trade-api/v2/margin/` |
| WS | `wss://external-api-margin-ws.demo.kalshi.co/trade-api/ws/v2/margin` | `wss://external-api-margin-ws.kalshi.com/trade-api/ws/v2/margin` |

## Tests

```bash
pytest -q
```

All tests use mocked HTTP/WS — no network and no secrets required. Order tests
assert dry-run never POSTs and create/cancel use the WRITE rate-limit bucket.

## Energy framework

See [`docs/ROADMAP.md`](docs/ROADMAP.md) for the year plan. Free data keys and
model providers are listed in [`.env.example`](.env.example). The oil expert
uses Strands when installed and keyed; otherwise it falls back to a
deterministic assessment. Agents cannot send orders.

Phase 1 adds history ingest and the 2026 Iran-war event study. See
[`docs/EVENT_STUDY_2026_IRAN.md`](docs/EVENT_STUDY_2026_IRAN.md).
Phase 2 adds the costed walk-forward. See
[`docs/COSTED_RESEARCH_PHASE2.md`](docs/COSTED_RESEARCH_PHASE2.md).
Phase 3 adds the paper routed book. See
[`docs/PAPER_ROUTED_BOOK.md`](docs/PAPER_ROUTED_BOOK.md).

## Energy universe (production reference)

| Ticker | Product | Reporting contract | Smallest order (underlying) |
|---|---|---|---|
| `KXWTIFUTURE` | WTI, constant 1-month | 100 barrels | 0.01 barrel |
| `KXBRENTFUTURE` | Brent, constant 1-month | 100 barrels | 0.01 barrel |
| `KXHHGASFUTURE` | Henry Hub, constant 1-month | 1,000 MMBtu | 0.1 MMBtu (underlying may be negative) |
| `KXRBOBFUTURE` | RBOB, rolling two-month | 10,000 gallons | 0.01 gallon |
| `KXDIESELFUTURE` | Diesel, rolling two-month | 10,000 gallons | 0.01 gallon |

Session: Sunday 6:00 p.m. ET through Friday 5:00 p.m. ET.
