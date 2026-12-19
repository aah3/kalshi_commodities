# Expert and quiet-week sleeve rebuild

Research only. No live orders. Same 2026 tape as Phase 2 and Phase 3.

## Expert rules

The rules expert now follows the Phase 1 finding:

- A first up jump can still be incomplete if Brent–WTI confirms.
- Confirmation is a wide Brent–WTI spread, or a sharp widening from an
  already elevated spread.
- US crude draws and builds do not confirm Gulf scarcity.
- A crash day is not a long. If Brent–WTI still confirms, stay flat. If
  confirmation has faded, the rules path may mark a fade.
- A quiet session with a wide spread is relative value, not a fresh long.

## Quiet-week sleeve rules

- Slow momentum stays flat unless the session is a $3 shock or Brent–WTI
  is at least $8 wide.
- Shock entries still need two confirming sessions and a 0.35 haircut.
- Quiet wide-spread sessions may run Phase 2 momentum at full research size.
- The paper router stays flat in a quiet week without Brent–WTI confirmation.
  On a quiet confirming day it routes Brent–WTI, not a fresh momentum long.
- Inventory surprise is no longer routed. Phase 1 found the US stock sign
  was wrong for this shock.
- Brent–WTI still trades only outside shock, with the structural-break halt.

## Re-scored results

Live history, 237 aligned sessions, 2026-01-02 to 2026-12-15.

| Book | Before rebuild | After rebuild |
|---|---|---|
| Slow momentum net | 175.27 | −398.72 |
| Slow momentum quiet | −77.22 | −69.30 |
| Slow momentum shock | 252.48 | −329.41 |
| Brent–WTI net | 40.52 | 40.52 |
| Paper equity | −154.42 | −62.88 |
| 5-session hit rate | 27.6% | 27.2% |
| Directional 5-session hit rate | 42.7% on 89 | 45.6% on 57 |
| Bullish / bearish / neutral | 82 / 8 / 147 | 37 / 22 / 178 |

The earlier momentum profit was mostly March war beta held through quiet
days. Taking that beta off leaves the later months. Brent–WTI is unchanged
and still only four trades. Paper lost less because the book is flatter:
152 sessions stayed flat, 48 used Brent–WTI, and 37 used slow momentum.
Calibration is still weak. The Phase 2 exit gate still fails. Live size
stays blocked.

## Reproduce

```bash
python cli.py energy-backtest
python cli.py energy-paper-replay
python cli.py energy-assess --offline --no-llm
pytest -q
```
