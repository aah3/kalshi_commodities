"""Gold gap snapback: the rule. Frozen in docs/perps/rules/strategy-gold-gap.md."""

from __future__ import annotations

import numpy as np
import pandas as pd

ENTRY_BP = 8.2  # twice the dearest usual round trip
MAX_HOLD = pd.Timedelta(minutes=60)
NORMAL_WINDOW = "24h"
NORMAL_MINUTES = 720  # needed before there is a normal gap


def drift(kalshi: pd.Series, reference: pd.Series) -> pd.DataFrame:
    """Gap between two prices at the same minute closes, and its distance from normal, in bp.

    Minutes where either price is missing are left out.
    """
    both = pd.concat({"kalshi": kalshi, "reference": reference}, axis=1).dropna().sort_index()
    if abs(np.log((both["kalshi"] / both["reference"]).median())) > 0.02:
        raise ValueError("prices are more than 2% apart: are both for the same amount?")
    both["gap"] = (both["kalshi"] / both["reference"] - 1) * 1e4
    both["normal"] = both["gap"].rolling(NORMAL_WINDOW, min_periods=NORMAL_MINUTES).median()
    both["drift"] = both["gap"] - both["normal"]
    return both


def decide(drift_bp: pd.Series, entry_bp: float = ENTRY_BP, max_hold: pd.Timedelta = MAX_HOLD) -> pd.Series:
    """Position wanted (1, 0 or -1) from each decision on; only changes are listed."""
    known = drift_bp.dropna()
    held, since, blocked = 0, None, 0  # blocked: side of a timed-out trade whose gap is still open
    out: dict[pd.Timestamp, float] = {}
    for time, d in zip(known.index, known.to_numpy(), strict=True):
        want = held
        if held and d * held >= 0:  # a long is held while the drift is negative
            want = 0
        elif held and time - since >= max_hold:
            want, blocked = 0, held
        if blocked and d * blocked >= 0:
            blocked = 0
        if not want and not blocked and abs(d) >= entry_bp:
            want = -int(np.sign(d))
        if want != held:
            out[time] = float(want)
            held, since = want, time
    return pd.Series(out, dtype=float, index=pd.DatetimeIndex(list(out), tz="UTC"))
