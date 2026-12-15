# Kalshi Commodities (Margin Futures)

Python 3.12 CLI for Kalshi **cash-settled margin futures**, starting with energy.
This is a new codebase in `aah3/kalshi_commodities`. It does **not** import or
modify the sports/event-contract bot in [`aah3/kalshi_bot`](https://github.com/aah3/kalshi_bot).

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
| data | Done | Read-only JSONL recorder (WS book/ticker, trades, funding, snapshots) |
| 4+ | Not started | Live order submission, strategy |

**Phase 3 never POSTs to `/margin/orders`.** The dry-run command only prints the
payload that *would* be sent. The recorder never places orders.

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

## CLI (live, with keys)

```bash
# Phase 1 — contract facts
python cli.py markets

# Phase 2 — book / account / watch
python cli.py book KXWTIFUTURE
python cli.py account
python cli.py watch KXWTIFUTURE

# Phase 3 — size in underlying units or USD notional → API contracts
python cli.py size KXWTIFUTURE --quantity 1          # 1 barrel → 100 API contracts
python cli.py size KXWTIFUTURE --notional 77 --price 0.77
python cli.py size KXHHGASFUTURE --quantity 0.1      # 0.1 MMBtu → 1 API contract

# Phase 3 — dry-run limit order (prints JSON; does NOT submit)
python cli.py dry-run KXWTIFUTURE --side buy --quantity 10 --price 0.7700
python cli.py dry-run KXWTIFUTURE --side sell --quantity 10 --price 0.77005

# Market-data recorder (read-only; energy is on production)
export KALSHI_ENV=production
python cli.py record --duration 60
python cli.py record --tickers KXWTIFUTURE KXBRENTFUTURE --duration 300
python cli.py record --data-dir data/prod   # Ctrl+C to stop
python cli.py backfill-funding --days 30
python cli.py backfill-funding --tickers KXWTIFUTURE --days 14
```

Unknown tickers are detected via `GET /margin/markets/{ticker}` **404**.
All sizes and prices use `Decimal` (Henry Hub may have a negative underlying).
Energy tickers resolve on **production** margin REST; demo may 404 them.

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
| `minimum_quantity` | 1.00 | Smallest order = 1 API contract = 0.01 barrel |

Product language “1 contract = 100 barrels” refers to the **reporting** contract.
Sizing in this CLI always targets **API contracts** from the live market fields.

## Phase 3 modules

| Module | Role |
|---|---|
| `margin/sizing.py` | Underlying / notional → API contracts; round down to quantum; reject below min |
| `margin/pricing.py` | Tick rounding (bid↓ / ask↑); dollars per contract; no 1–99¢ clamp |
| `margin/risk_checks.py` | Market open, margin-cash estimate, liquidation distance |
| `margin/orders.py` | Dry-run `POST /margin/orders` payload builder (**no HTTP write**) |

### Dry-run create-order assumptions

From [Create Order](https://docs.kalshi.com/margin-rest/orders/create-order):

- Path: `POST /trade-api/v2/margin/orders` (never called in Phase 3)
- Required: `client_order_id`, `side` (`bid`\|`ask`), `count` (fp string), `price` (dollars/contract), `time_in_force`, `self_trade_prevention_type`
- CLI `buy`/`sell` map to `bid`/`ask`
- Defaults: `time_in_force=good_till_canceled`, `self_trade_prevention_type=taker_at_cross`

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

## Hosts

| | Demo | Production |
|---|---|---|
| REST | `https://external-api.demo.kalshi.co/trade-api/v2/margin/` | `https://external-api.kalshi.com/trade-api/v2/margin/` |
| WS | `wss://external-api-margin-ws.demo.kalshi.co/trade-api/ws/v2/margin` | `wss://external-api-margin-ws.kalshi.com/trade-api/ws/v2/margin` |

## Tests

```bash
pytest -q
```

All tests use mocked HTTP/WS — no network and no secrets required. Dry-run tests
assert no `POST` / `/orders` traffic.

## Energy universe (reference)

| Ticker | Product | Reporting contract | Smallest order (underlying) |
|---|---|---|---|
| `KXWTIFUTURE` | WTI, constant 1-month | 100 barrels | 0.01 barrel |
| `KXBRENTFUTURE` | Brent, constant 1-month | 100 barrels | 0.01 barrel |
| `KXHHGASFUTURE` | Henry Hub, constant 1-month | 1,000 MMBtu | 0.1 MMBtu (underlying may be negative) |
| `KXRBOBFUTURE` | RBOB, rolling two-month | 10,000 gallons | 0.01 gallon |
| `KXDIESELFUTURE` | Diesel, rolling two-month | 10,000 gallons | 0.01 gallon |

Session: Sunday 6:00 p.m. ET through Friday 5:00 p.m. ET.
