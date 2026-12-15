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
| 3+ | Not started | Orders, strategy |

**No orders and no strategy in Phase 2.**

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

# Phase 2 — order book + dollar funding caps / estimate
python cli.py book KXWTIFUTURE
python cli.py book KXHHGASFUTURE --depth 15

# Phase 2 — margin cash (separate from event-contract cash), positions, liq prices
python cli.py account

# Phase 2 — stream book (+ ticker) over margin WebSocket
python cli.py watch KXWTIFUTURE
python cli.py watch   # all five energy tickers
```

Unknown tickers are detected via `GET /margin/markets/{ticker}` **404**, never
treated as an empty book. Prices and sizes use `Decimal` (Henry Hub may trade
with a negative underlying / price).

## Hosts

| | Demo | Production |
|---|---|---|
| REST | `https://external-api.demo.kalshi.co/trade-api/v2/margin/` | `https://external-api.kalshi.com/trade-api/v2/margin/` |
| WS | `wss://external-api-margin-ws.demo.kalshi.co/trade-api/ws/v2/margin` | `wss://external-api-margin-ws.kalshi.com/trade-api/ws/v2/margin` |

Auth matches event contracts: RSA-PSS headers `KALSHI-ACCESS-KEY`,
`KALSHI-ACCESS-TIMESTAMP`, `KALSHI-ACCESS-SIGNATURE`. Signed message is
`{timestamp_ms}{METHOD}{path}` with query string removed and body excluded;
REST paths include `/trade-api/v2`, WS handshake signs `/trade-api/ws/v2/margin`.
Margin WebSocket timestamps use Unix milliseconds (`*_ms`).

## REST endpoints used (Phase 2)

| Call | Endpoint |
|---|---|
| Market / unknown-ticker check | `GET /margin/markets/{ticker}` |
| Order book | `GET /margin/markets/{ticker}/orderbook` |
| Funding estimate | `GET /margin/funding_rates/estimate?ticker=` |
| Funding caps on market | fields `funding_cap`, `funding_deadband`, `funding_limit_unit` |
| Margin cash | `GET /margin/balance?compute_available_balance=true` |
| Positions | `GET /margin/positions` |
| Liquidation prices | `GET /margin/risk` → `estimated_liquidation_price` |
| System thresholds | `GET /margin/risk_parameters` |

## Tests

```bash
pytest -q
```

All tests use mocked HTTP/WS — no network and no secrets required.

## Energy universe (reference)

| Ticker | Product | Reporting contract | Smallest order |
|---|---|---|---|
| `KXWTIFUTURE` | WTI, constant 1-month | 100 barrels | 0.01 barrel |
| `KXBRENTFUTURE` | Brent, constant 1-month | 100 barrels | 0.01 barrel |
| `KXHHGASFUTURE` | Henry Hub, constant 1-month | 1,000 MMBtu | 0.1 MMBtu (underlying may be negative) |
| `KXRBOBFUTURE` | RBOB, rolling two-month | 10,000 gallons | 0.01 gallon |
| `KXDIESELFUTURE` | Diesel, rolling two-month | 10,000 gallons | 0.01 gallon |

Session: Sunday 6:00 p.m. ET through Friday 5:00 p.m. ET.

**Note:** energy tickers resolve on **production** margin REST; demo may 404 them.
`/margin/enabled`, `/margin/balance`, `/margin/positions`, and `/margin/risk` require auth.
