# Kalshi Commodities (Margin Futures)

Python 3.12 CLI for Kalshi **cash-settled margin futures**, starting with energy.
This is a new codebase in `aah3/kalshi_commodities`. It does **not** import or
modify the sports/event-contract bot in [`aah3/kalshi_bot`](https://github.com/aah3/kalshi_bot).

**Layout:** flat package at the repository root (same style as `kalshi_bot`:
`config.py`, `credentials/`, `execution/`, …). Auth/logging helpers were copied
from `kalshi_bot` and retargeted at this project's `config.py`. Databases default
to `margin_demo.db` / `margin_prod.db` — never `kalshi_bot_*.db`.

## Scope (Phase 0–1)

- **Phase 0:** scaffold, credentials (RSA-PSS), rate limiter, structured logger,
  kill-switch sentinel helpers.
- **Phase 1:** read-only market facts via signed REST (`/margin/enabled`,
  `/margin/markets/{ticker}`). **No orders, no WebSocket, no strategy.**

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # fill KALSHI_DEMO_* / KALSHI_PROD_* keys
```

Verify config (prints env, margin REST base, credential source):

```bash
python -c "import config"
```

## CLI

```bash
python cli.py markets
```

Prints, per energy ticker (`KXWTIFUTURE`, `KXBRENTFUTURE`, `KXHHGASFUTURE`,
`KXRBOBFUTURE`, `KXDIESELFUTURE`):

- `contract_size`, `underlying_multiplier`, `tick_size`
- `fractional_trading_enabled`
- schedule: open now, next open, next close (America/New_York)
- trading `status`

Unknown tickers surface as HTTP **404** (not an empty book). If margin is not
enabled on the account, the CLI exits with a clear error.

**Note:** as of Phase 1 probing, the five energy tickers resolve on **production**
margin REST; demo may 404 them even though other (e.g. equity) perps are listed.
`/margin/enabled` always requires auth.

## Hosts

| | Demo | Production |
|---|---|---|
| REST | `https://external-api.demo.kalshi.co/trade-api/v2/margin/` | `https://external-api.kalshi.com/trade-api/v2/margin/` |
| WS (Phase 2+) | `wss://external-api-margin-ws.demo.kalshi.co/trade-api/ws/v2/margin` | `wss://external-api-margin-ws.kalshi.com/trade-api/ws/v2/margin` |

Auth matches event contracts: RSA-PSS headers `KALSHI-ACCESS-KEY`,
`KALSHI-ACCESS-TIMESTAMP`, `KALSHI-ACCESS-SIGNATURE`. Signed message is
`{timestamp_ms}{METHOD}{path}` with query string removed and body excluded;
path includes the `/trade-api/v2` prefix.

## Tests

```bash
pytest -q
```

All tests use mocked HTTP — no network and no secrets required.

## Energy universe (reference)

| Ticker | Product | Contract size | Smallest order |
|---|---|---|---|
| `KXWTIFUTURE` | WTI, constant 1-month | 100 barrels | 0.01 barrel |
| `KXBRENTFUTURE` | Brent, constant 1-month | 100 barrels | 0.01 barrel |
| `KXHHGASFUTURE` | Henry Hub, constant 1-month | 1,000 MMBtu | 0.1 MMBtu (underlying may be negative) |
| `KXRBOBFUTURE` | RBOB, rolling two-month | 10,000 gallons | 0.01 gallon |
| `KXDIESELFUTURE` | Diesel, rolling two-month | 10,000 gallons | 0.01 gallon |

Session: Sunday 6:00 p.m. ET through Friday 5:00 p.m. ET.
