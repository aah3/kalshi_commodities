"""Persist paper-runner positions, cash, and fills so a restart can resume.

No live orders. Status file is also what ``cli.py status`` reads.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from research.account import SimAccount
from research.portfolio import PortfolioAccount

_ZERO = Decimal("0")


def _dec(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return format(value, "f")


def _parse_dec(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


@dataclass
class LegSnapshot:
    ticker: str
    cash: Decimal
    position: Decimal
    entry_price: Decimal | None
    mark: Decimal | None
    realized_pnl: Decimal
    fees: Decimal
    funding_paid: Decimal
    funding_received: Decimal

    def to_json(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "cash": _dec(self.cash),
            "position": _dec(self.position),
            "entry_price": _dec(self.entry_price),
            "mark": _dec(self.mark),
            "realized_pnl": _dec(self.realized_pnl),
            "fees": _dec(self.fees),
            "funding_paid": _dec(self.funding_paid),
            "funding_received": _dec(self.funding_received),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> LegSnapshot:
        return cls(
            ticker=str(data["ticker"]),
            cash=_parse_dec(data.get("cash")) or _ZERO,
            position=_parse_dec(data.get("position")) or _ZERO,
            entry_price=_parse_dec(data.get("entry_price")),
            mark=_parse_dec(data.get("mark")),
            realized_pnl=_parse_dec(data.get("realized_pnl")) or _ZERO,
            fees=_parse_dec(data.get("fees")) or _ZERO,
            funding_paid=_parse_dec(data.get("funding_paid")) or _ZERO,
            funding_received=_parse_dec(data.get("funding_received")) or _ZERO,
        )

    @classmethod
    def from_account(cls, acct: SimAccount) -> LegSnapshot:
        return cls(
            ticker=acct.ticker,
            cash=acct.cash,
            position=acct.position,
            entry_price=acct.entry_price,
            mark=acct.mark,
            realized_pnl=acct.realized_pnl,
            fees=acct.fees_paid,
            funding_paid=acct.funding_paid,
            funding_received=acct.funding_received,
        )

    def apply(self, acct: SimAccount) -> None:
        acct.cash = self.cash
        acct.position = self.position
        acct.entry_price = self.entry_price
        acct.mark = self.mark
        acct.realized_pnl = self.realized_pnl
        acct.fees_paid = self.fees
        acct.funding_paid = self.funding_paid
        acct.funding_received = self.funding_received
        if self.mark is not None:
            acct.set_mark(self.mark)


@dataclass
class RunnerState:
    strategy: str
    mode: str
    tickers: tuple[str, ...]
    starting_cash: Decimal
    legs: dict[str, LegSnapshot]
    fills: list[dict[str, Any]] = field(default_factory=list)
    last_event_ts_ms: int | None = None
    updated_at: str = ""
    session_action: str = ""
    notes: list[str] = field(default_factory=list)
    strategy_state: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "strategy": self.strategy,
            "mode": self.mode,
            "tickers": list(self.tickers),
            "starting_cash": _dec(self.starting_cash),
            "legs": {t: leg.to_json() for t, leg in self.legs.items()},
            "fills": self.fills[-200:],
            "last_event_ts_ms": self.last_event_ts_ms,
            "updated_at": self.updated_at or datetime.now(timezone.utc).isoformat(),
            "session_action": self.session_action,
            "notes": self.notes[-20:],
            "strategy_state": self.strategy_state,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> RunnerState:
        legs_raw = data.get("legs") or {}
        legs = {t: LegSnapshot.from_json(snap) for t, snap in legs_raw.items()}
        return cls(
            strategy=str(data.get("strategy") or ""),
            mode=str(data.get("mode") or "paper"),
            tickers=tuple(data.get("tickers") or ()),
            starting_cash=_parse_dec(data.get("starting_cash")) or _ZERO,
            legs=legs,
            fills=list(data.get("fills") or []),
            last_event_ts_ms=data.get("last_event_ts_ms"),
            updated_at=str(data.get("updated_at") or ""),
            session_action=str(data.get("session_action") or ""),
            notes=list(data.get("notes") or []),
            strategy_state=dict(data.get("strategy_state") or {}),
        )


def state_paths(state_dir: str | Path) -> tuple[Path, Path]:
    root = Path(state_dir)
    return root / "state.json", root / "status.json"


def _text(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def commodity_status_view(state: RunnerState) -> dict[str, Any] | None:
    """Fields ``cli.py status`` prints for a commodity_zscore paper book.

    Read from the saved legs and strategy_state. No market call.
    Entry fields are null when the position is flat. Account P&L is
    mark-to-market equity minus starting cash: cash + position * mark - start.
    Per-contract P&L is mark - entry when long and entry - mark when short.
    """
    if state.strategy != "commodity_zscore":
        return None
    ticker = state.tickers[0] if state.tickers else ""
    leg = state.legs.get(ticker)
    if leg is None and len(state.legs) == 1:
        ticker, leg = next(iter(state.legs.items()))
    if leg is None:
        return None
    position = leg.position
    if position > 0:
        side = "long"
    elif position < 0:
        side = "short"
    else:
        side = "flat"
    open_leg = position != 0
    entry = leg.entry_price if open_leg else None
    mark = leg.mark
    pnl_per: Decimal | None = None
    if open_leg and entry is not None and mark is not None:
        pnl_per = (mark - entry) if position > 0 else (entry - mark)
    if open_leg and mark is None:
        account_pnl: Decimal | None = None
    else:
        mtm = mark if mark is not None else _ZERO
        account_pnl = leg.cash + position * mtm - state.starting_cash
    saved = state.strategy_state or {}
    return {
        "side": side,
        "cost_basis": _dec(entry) if open_leg else None,
        "last_price": _dec(mark),
        "pnl_per_contract": _dec(pnl_per) if open_leg else None,
        "account_pnl": _dec(account_pnl) if account_pnl is not None else None,
        "z_entry": _text(saved.get("entry_z")) if open_leg else None,
        "z": _text(saved.get("current_z")),
        "take_profit": _text(saved.get("active_take_profit")) if open_leg else None,
        "take_profit_pct": _text(saved.get("tp_pct")) if open_leg else None,
        "stop_loss": _text(saved.get("active_stop_loss")) if open_leg else None,
        "stop_loss_pct": _text(saved.get("sl_pct")) if open_leg else None,
    }


def _leg_quote(leg: LegSnapshot | None) -> dict[str, str | None]:
    """Entry fill and last mark for one saved leg.

    Cost basis is the fill price and is null when that leg is flat or has no
    snapshot. Last price is the saved mark, including when the leg is flat.
    """
    if leg is None:
        return {"cost_basis": None, "last_price": None}
    open_leg = leg.position != _ZERO
    entry = leg.entry_price if open_leg else None
    return {
        "cost_basis": _dec(entry) if open_leg else None,
        "last_price": _dec(leg.mark),
    }


def spread_status_view(state: RunnerState) -> dict[str, Any] | None:
    """Fields ``cli.py status`` prints for a brent_wti_spread paper book.

    Side comes from the two leg positions. Each leg's cost basis is that
    leg's entry fill and is null when the leg is flat. Each leg's last price
    is its saved mark, including when flat. Entry spread, entry z, current z,
    unrealized spread PnL, and locked take-profit / stop-loss come from the
    saved strategy state. Those entry fields are null when the book is flat.
    Unrealized spread PnL is the strategy's mark-to-entry dollar PnL of both
    legs (the figure compared with the percent exits). If that was not saved,
    it is the sum of each leg's position × (mark − entry).
    """
    if state.strategy != "brent_wti_spread":
        return None
    brent = "KXBRENTFUTURE"
    wti = "KXWTIFUTURE"
    for ticker in state.tickers:
        if "BRENT" in ticker:
            brent = ticker
        elif "WTI" in ticker:
            wti = ticker
    leg_b = state.legs.get(brent)
    leg_w = state.legs.get(wti)
    if leg_b is None and leg_w is None:
        return None
    pb = leg_b.position if leg_b is not None else _ZERO
    pw = leg_w.position if leg_w is not None else _ZERO
    open_book = pb != _ZERO or pw != _ZERO
    if not open_book:
        side = "flat"
    elif pb > 0 and pw <= 0:
        side = "long_brent_short_wti"
    elif pb < 0 and pw >= 0:
        side = "short_brent_long_wti"
    else:
        side = "open"
    saved = state.strategy_state or {}
    unreal: str | None = None
    if open_book:
        unreal = _text(saved.get("unrealized_spread_pnl"))
        if unreal is None and leg_b is not None and leg_w is not None:
            pnl = _ZERO
            priced = True
            for leg in (leg_b, leg_w):
                if leg.entry_price is None or leg.mark is None:
                    priced = False
                    break
                pnl += leg.position * (leg.mark - leg.entry_price)
            if priced:
                unreal = _dec(pnl)
    return {
        "side": side,
        "legs": {
            brent: _leg_quote(leg_b),
            wti: _leg_quote(leg_w),
        },
        "entry_spread": _text(saved.get("entry_spread")) if open_book else None,
        "z_entry": _text(saved.get("entry_z")) if open_book else None,
        "z": _text(saved.get("current_z")),
        "unrealized_spread_pnl": unreal if open_book else None,
        "take_profit": _text(saved.get("active_take_profit")) if open_book else None,
        "take_profit_pct": _text(saved.get("tp_pct")) if open_book else None,
        "stop_loss": _text(saved.get("active_stop_loss")) if open_book else None,
        "stop_loss_pct": _text(saved.get("sl_pct")) if open_book else None,
    }


def _status_views(state: RunnerState) -> dict[str, Any]:
    extra: dict[str, Any] = {}
    commodity = commodity_status_view(state)
    spread = spread_status_view(state)
    if commodity is not None:
        extra["commodity"] = commodity
    if spread is not None:
        extra["spread"] = spread
    return extra


def save_runner_state(state: RunnerState, state_dir: str | Path) -> Path:
    root = Path(state_dir)
    root.mkdir(parents=True, exist_ok=True)
    state.updated_at = datetime.now(timezone.utc).isoformat()
    path, status_path = state_paths(root)
    payload = state.to_json()
    views = _status_views(state)
    payload.update(views)
    path.write_text(json.dumps(payload, indent=2) + "\n")
    status = {
        "mode": state.mode,
        "strategy": state.strategy,
        "tickers": list(state.tickers),
        "positions": {t: leg.to_json()["position"] for t, leg in state.legs.items()},
        "cash": _dec(sum((leg.cash for leg in state.legs.values()), _ZERO)),
        "last_event_ts_ms": state.last_event_ts_ms,
        "session_action": state.session_action,
        "updated_at": state.updated_at,
        "notes": state.notes[-5:],
    }
    status.update(views)
    status_path.write_text(json.dumps(status, indent=2) + "\n")
    return path


def load_runner_state(state_dir: str | Path) -> RunnerState | None:
    path, _ = state_paths(state_dir)
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        return None
    return RunnerState.from_json(data)


def load_status(state_dir: str | Path) -> dict[str, Any] | None:
    _, status_path = state_paths(state_dir)
    if status_path.exists():
        data = json.loads(status_path.read_text())
        return data if isinstance(data, dict) else None
    state = load_runner_state(state_dir)
    if state is None:
        return None
    status = {
        "mode": state.mode,
        "strategy": state.strategy,
        "tickers": list(state.tickers),
        "positions": {t: format(leg.position, "f") for t, leg in state.legs.items()},
        "cash": _dec(sum((leg.cash for leg in state.legs.values()), _ZERO)),
        "last_event_ts_ms": state.last_event_ts_ms,
        "session_action": state.session_action,
        "updated_at": state.updated_at,
        "notes": list(state.notes[-5:]),
    }
    status.update(_status_views(state))
    return status


def snapshot_account(acct: SimAccount) -> LegSnapshot:
    return LegSnapshot.from_account(acct)


def snapshot_portfolio(port: PortfolioAccount) -> dict[str, LegSnapshot]:
    return {t: LegSnapshot.from_account(leg) for t, leg in port.legs.items()}


def fills_to_json(fills: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for f in fills[-200:]:
        out.append(
            {
                "ts_ms": f.ts_ms,
                "ticker": f.ticker,
                "side": f.side,
                "quantity": _dec(f.quantity),
                "price": _dec(f.price),
                "fee": _dec(f.fee),
                "reason": f.reason,
                "is_paper": f.is_paper,
            }
        )
    return out
