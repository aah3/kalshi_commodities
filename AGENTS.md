# Agent notes for this repository

This is an energy trading research codebase. Kalshi is the default venue.

## Do

- Read `docs/ROADMAP.md` and `docs/ARCHITECTURE.md` before adding features.
- Keep strategies and agents away from live order placement.
- Add tests that do not hit the network.
- Use `Decimal` for money and Kalshi sizes.
- Prefer free official data APIs listed in `docs/DATA_SOURCES.md`.

## Do not

- Commit `.env`, keys, or `data/` runtime files.
- Let an LLM send orders.
- Treat 1-minute z-score paper P&L as proof of edge.
- Loosen live caps without an explicit user request.

## Useful commands

```bash
pytest -q
python cli.py venues
python cli.py energy-snapshot --offline
python cli.py energy-assess --offline
python cli.py energy-route --offline
python cli.py energy-phase4 --offline
```
