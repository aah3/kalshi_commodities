# Venues

Strategies speak in instruments and target notionals. Venues translate that
into local symbols, sessions, and order types.

## Protocol

`energy.venues.base.Venue`:

- `name`
- `list_instruments()`
- `get_quote(symbol)`
- `session_open()`

Order placement is intentionally absent from the venue adapter. Phase 4
builds dry-run Kalshi intents beside the adapter. Live sends stay on the
existing Kalshi CLI gates, and energy live size stays blocked by the
research results.

## Kalshi (default)

`KalshiVenue` maps:

| Framework symbol | Kalshi ticker |
|---|---|
| `BRENT` | `KXBRENTFUTURE` |
| `WTI` | `KXWTIFUTURE` |
| `HH` | `KXHHGASFUTURE` |
| `RBOB` | `KXRBOBFUTURE` |
| `DIESEL` | `KXDIESELFUTURE` |

These are cash-settled constant-maturity margin contracts, not ICE futures
and not classic crypto perpetuals. Funding still matters.

## Paper venue

`PaperVenue` serves fixture quotes for tests and offline CLI.

## Later adapters

Interactive Brokers or another futures broker for ICE Brent / NYMEX WTI.
Each adapter owns symbol maps, calendars, and contract multipliers.

Select with `ENERGY_VENUE=kalshi` (default) or `paper`.
