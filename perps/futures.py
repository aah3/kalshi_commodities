"""Returns on dated futures, one contract at a time, with explicit rolls."""

from __future__ import annotations

import pandas as pd


def roll_contracts(prices: pd.DataFrame, expiry: pd.Series, days_before: int) -> pd.DataFrame:
    """Hold the nearest contract and move to the next before it expires.

    prices: one column per contract, one row per trading day. expiry: last trading
    day by contract. The switch happens at the close ``days_before`` trading days
    before expiry. ``roll`` marks the first day of a new contract, when the
    backtester charges for both legs. ``index`` compounds the returns, so it can be
    traded in place of a price, but its level is not a price anyone quoted.
    """
    order = expiry.loc[prices.columns].sort_values()
    cutoffs = {}
    for contract, last in order.items():
        position = prices.index.searchsorted(last, side="right") - 1 - days_before
        cutoffs[contract] = prices.index[position] if position >= 0 else None
    changes = prices / prices.shift(1) - 1
    rows, held = [], None
    for day in prices.index:
        contract = next((c for c in order.index
                         if order[c] > prices.index[-1] or (cutoffs[c] is not None and day <= cutoffs[c])), None)
        if contract is None:
            break  # no later contract in the data
        change = changes.at[day, contract]
        if rows and pd.isna(change):
            raise ValueError(f"{contract} has no return on {day:%Y-%m-%d}")
        rows.append({"day": day, "contract": contract, "return": 0.0 if not rows else change,
                     "roll": held is not None and contract != held})
        held = contract
    out = pd.DataFrame(rows).set_index("day")
    out["index"] = (1 + out["return"]).cumprod()
    return out
