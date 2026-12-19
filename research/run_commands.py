"""CLI for the long-running runner and status. Paper is the default and never sends."""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import config
from credentials.credential_manager import CredentialManager
from credentials.env_credentials import CredentialError
from margin.client import MarginNotFoundError
from margin.safety import SafetyError
from research.live_gates import LiveGateError, require_live_runner_gates
from research.runner_state import load_status

RUNNER_STRATEGIES = ("funding_carry", "brent_wti_spread", "commodity_zscore")
# Empty: commodity_zscore may run live behind the same gates as the other runners.
PAPER_ONLY_STRATEGIES: frozenset[str] = frozenset()


def _load_creds() -> CredentialManager | int:
    try:
        return CredentialManager()
    except CredentialError as exc:
        print(f"error: credentials unavailable: {exc}", file=sys.stderr)
        return 2


def _strategy_kwargs(
    *,
    ticker: str,
    target_contracts: str | None,
    hedge_ratio: str | None,
    base_notional: str | None,
    lookback: int | None,
    z_enter: str | None,
    z_exit: str | None,
    momentum: bool,
    take_profit: str | None = None,
    stop_loss: str | None = None,
    vol_lookback: int | None = None,
    stop_vol_mult: str | None = None,
    take_profit_vol_mult: str | None = None,
    take_profit_pct: str | None = None,
    stop_loss_pct: str | None = None,
    signal_exit: bool = False,
) -> dict:
    raw: dict = {"ticker": ticker}
    if target_contracts is not None:
        raw["target_contracts"] = target_contracts
    if hedge_ratio is not None:
        raw["hedge_ratio"] = Decimal(hedge_ratio)
    if base_notional is not None:
        raw["base_notional_usd"] = Decimal(base_notional)
    if lookback is not None:
        raw["lookback"] = lookback
    if z_enter is not None:
        raw["z_enter"] = Decimal(z_enter)
    if z_exit is not None:
        raw["z_exit"] = Decimal(z_exit)
    if take_profit is not None:
        raw["take_profit"] = Decimal(take_profit)
    if stop_loss is not None:
        raw["stop_loss"] = Decimal(stop_loss)
    if vol_lookback is not None:
        raw["vol_lookback"] = vol_lookback
    if stop_vol_mult is not None:
        raw["stop_vol_mult"] = Decimal(stop_vol_mult)
    if take_profit_vol_mult is not None:
        raw["take_profit_vol_mult"] = Decimal(take_profit_vol_mult)
    if take_profit_pct is not None:
        raw["take_profit_pct"] = Decimal(take_profit_pct)
    if stop_loss_pct is not None:
        raw["stop_loss_pct"] = Decimal(stop_loss_pct)
    if signal_exit:
        raw["signal_exit"] = True
    if momentum:
        raw["mode"] = "momentum"
        raw["momentum"] = True
    return raw


def default_state_dir(
    state_dir: str | None,
    *,
    strategy: str | None = None,
    ticker: str | None = None,
) -> Path:
    if state_dir:
        return Path(state_dir)
    base = Path(config.DATA_DIR) / "runner"
    if strategy == "commodity_zscore":
        # Own directory so it does not resume another strategy's book.
        return base / "commodity_zscore" / (ticker or "KXWTIFUTURE").upper()
    return base


async def cmd_run(
    *,
    strategy: str,
    mode: str = "paper",
    ticker: str = "KXWTIFUTURE",
    starting_cash: str = "1000",
    state_dir: str | None = None,
    confirm_prod: bool = False,
    cancel_on_exit: bool = False,
    flatten_on_exit: bool = True,
    heartbeat: float = 30.0,
    target_contracts: str | None = None,
    hedge_ratio: str | None = None,
    base_notional: str | None = None,
    lookback: int | None = None,
    z_enter: str | None = None,
    z_exit: str | None = None,
    momentum: bool = False,
    take_profit: str | None = None,
    stop_loss: str | None = None,
    vol_lookback: int | None = None,
    stop_vol_mult: str | None = None,
    take_profit_vol_mult: str | None = None,
    take_profit_pct: str | None = None,
    stop_loss_pct: str | None = None,
    signal_exit: bool = False,
) -> int:
    """
    Long-running strategy process.

    ``mode=paper`` (default) simulates fills and never imports margin.trading.
    ``mode=live`` is refused unless --confirm-prod and KALSHI_ALLOW_PROD_ORDERS=1.
    """
    key = strategy.strip().lower().replace("-", "_")
    if key not in RUNNER_STRATEGIES:
        print(
            f"error: run supports only {', '.join(RUNNER_STRATEGIES)} (got {strategy!r})",
            file=sys.stderr,
        )
        return 2
    if mode not in ("paper", "live"):
        print("error: --mode must be paper (default) or live", file=sys.stderr)
        return 2
    if key in PAPER_ONLY_STRATEGIES and mode == "live":
        print(
            f"error: {key} is research/paper only and cannot send orders. "
            "Use --mode paper.",
            file=sys.stderr,
        )
        return 2

    root = default_state_dir(state_dir, strategy=key, ticker=ticker)
    kwargs = _strategy_kwargs(
        ticker=ticker,
        target_contracts=target_contracts,
        hedge_ratio=hedge_ratio,
        base_notional=base_notional,
        lookback=lookback,
        z_enter=z_enter,
        z_exit=z_exit,
        momentum=momentum,
        take_profit=take_profit,
        stop_loss=stop_loss,
        vol_lookback=vol_lookback,
        stop_vol_mult=stop_vol_mult,
        take_profit_vol_mult=take_profit_vol_mult,
        take_profit_pct=take_profit_pct,
        stop_loss_pct=stop_loss_pct,
        signal_exit=signal_exit,
    )

    if mode == "live":
        try:
            decision = require_live_runner_gates(mode="live", confirm_prod=confirm_prod)
        except (LiveGateError, SafetyError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(
            f"LIVE {key} gate={decision.mode} env={config.ENV} "
            f"(real orders; caps "
            f"per_order={config.MAX_NOTIONAL_PER_ORDER_USD} "
            f"open={config.MAX_TOTAL_OPEN_NOTIONAL_USD} "
            f"pos={config.MAX_POSITION_ABS_CONTRACTS})",
            flush=True,
        )
        creds = _load_creds()
        if isinstance(creds, int):
            return creds
        # Import only after every gate has passed.
        from research.live_runner import run_live

        try:
            return await run_live(
                strategy_name=key,
                credentials=creds,
                confirm_prod=True,
                ticker=ticker,
                state_dir=str(root),
                strategy_kwargs=kwargs,
                heartbeat_seconds=heartbeat,
                cancel_on_exit=cancel_on_exit,
                flatten_on_exit=flatten_on_exit,
            )
        except MarginNotFoundError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    label = "KXBRENTFUTURE+KXWTIFUTURE" if key == "brent_wti_spread" else ticker
    print(
        f"paper {key} on {label} "
        f"state={root} (SIMULATED fills only — never sends orders)",
        flush=True,
    )
    creds = _load_creds()
    if isinstance(creds, int):
        return creds
    from research.paper_runner import run_paper

    try:
        return await run_paper(
            strategy_name=key,
            credentials=creds,
            ticker=ticker,
            starting_cash=starting_cash,
            state_dir=root,
            strategy_kwargs=kwargs,
            heartbeat_seconds=heartbeat,
            flatten_on_exit=flatten_on_exit,
        )
    except MarginNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def _print_commodity_status(block: dict) -> None:
    """Print the commodity leg saved in the runner state. Blank means unset."""

    def cell(key: str) -> str:
        value = block.get(key)
        if value is None:
            return ""
        return str(value)

    print(f"side={cell('side')}")
    print(f"cost_basis={cell('cost_basis')}")
    print(f"last_price={cell('last_price')}")
    print(f"pnl_per_contract={cell('pnl_per_contract')}")
    print(f"account_pnl={cell('account_pnl')}")
    print(f"z_entry={cell('z_entry')}")
    print(f"z={cell('z')}")
    take_profit = f"take_profit={cell('take_profit')}"
    if block.get("take_profit_pct") not in (None, ""):
        take_profit += f" pct={block['take_profit_pct']}"
    print(take_profit)
    stop_loss = f"stop_loss={cell('stop_loss')}"
    if block.get("stop_loss_pct") not in (None, ""):
        stop_loss += f" pct={block['stop_loss_pct']}"
    print(stop_loss)


def _print_spread_status(block: dict) -> None:
    """Print the Brent–WTI hold saved in the runner state. Blank means unset."""

    def cell(key: str, src: dict | None = None) -> str:
        value = (block if src is None else src).get(key)
        if value is None:
            return ""
        return str(value)

    print(f"side={cell('side')}")
    legs = block.get("legs")
    if isinstance(legs, dict):
        for ticker, leg in legs.items():
            src = leg if isinstance(leg, dict) else {}
            print(f"{ticker} cost_basis={cell('cost_basis', src)}")
            print(f"{ticker} last_price={cell('last_price', src)}")
    print(f"entry_spread={cell('entry_spread')}")
    print(f"z_entry={cell('z_entry')}")
    print(f"z={cell('z')}")
    print(f"unrealized_spread_pnl={cell('unrealized_spread_pnl')}")
    take_profit = f"take_profit={cell('take_profit')}"
    if block.get("take_profit_pct") not in (None, ""):
        take_profit += f" pct={block['take_profit_pct']}"
    print(take_profit)
    stop_loss = f"stop_loss={cell('stop_loss')}"
    if block.get("stop_loss_pct") not in (None, ""):
        stop_loss += f" pct={block['stop_loss_pct']}"
    print(stop_loss)


def cmd_status(*, state_dir: str | None = None) -> int:
    """Print last runner heartbeat snapshot (mode, strategy, positions, last event)."""
    root = default_state_dir(state_dir)
    status = load_status(root)
    if status is None:
        print(f"status: no runner state in {root}")
        return 1
    positions = status.get("positions") or {}
    pos_txt = ", ".join(f"{t}={q}" for t, q in positions.items()) or "(flat)"
    print(f"mode={status.get('mode')}")
    print(f"strategy={status.get('strategy')}")
    print(f"tickers={','.join(status.get('tickers') or [])}")
    print(f"positions={pos_txt}")
    print(f"cash={status.get('cash')}")
    commodity = status.get("commodity")
    if isinstance(commodity, dict):
        _print_commodity_status(commodity)
    spread = status.get("spread")
    if isinstance(spread, dict):
        _print_spread_status(spread)
    print(f"session={status.get('session_action')}")
    print(f"last_event_ts_ms={status.get('last_event_ts_ms')}")
    print(f"updated_at={status.get('updated_at')}")
    notes = status.get("notes") or []
    if notes:
        print("notes:")
        for n in notes:
            print(f"  - {n}")
    return 0
