"""CLI implementations for backtest / paper / validate (keeps cli.py thin). Never sends orders."""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import config
from credentials.credential_manager import CredentialManager
from credentials.env_credentials import CredentialError
from margin.client import MarginNotFoundError
from research.engine import run_backtest_from_data_dir
from research.fees import resolve_fee_schedule
from research.multi_engine import run_multi_backtest_from_data_dir
from research.paper import MultiTickerPaperTrader, PaperTrader
from research.reports import compare_reports, format_backtest_report
from research.strategies import MULTI_LEG_STRATEGIES, build_strategy
from research.types import FillModelConfig, SpreadRiskConfig
from research.validate import format_validation, run_research_validation


def _load_creds() -> CredentialManager | int:
    try:
        return CredentialManager()
    except CredentialError as exc:
        print(f"error: credentials unavailable: {exc}", file=sys.stderr)
        return 2


def _fill_cfg(
    *,
    taker_fee: str | None,
    slippage_bps: str | None,
    data_dir: str | Path | None = None,
) -> FillModelConfig:
    """Resolve fee rates (CLI override → recorded JSONL → SCM default) into FillModelConfig."""
    taker_override = Decimal(taker_fee) if taker_fee is not None else None
    schedule = resolve_fee_schedule(
        data_dir=data_dir,
        taker_override=taker_override,
        maker_override=None,
    )
    kwargs: dict = {
        "taker_fee_rate": schedule.taker_fee_rate,
        "maker_fee_rate": schedule.maker_fee_rate,
        "fee_source": schedule.source,
    }
    if slippage_bps is not None:
        kwargs["extra_slippage_bps"] = Decimal(slippage_bps)
    return FillModelConfig(**kwargs)


def _signal_kwargs_from_cli(
    *,
    lookback: int | None,
    z_enter: str | None,
    z_exit: str | None,
    momentum: bool,
    take_profit: str | None,
    stop_loss: str | None,
    vol_lookback: int | None = None,
    stop_vol_mult: str | None = None,
    take_profit_vol_mult: str | None = None,
    take_profit_pct: str | None = None,
    stop_loss_pct: str | None = None,
    signal_exit: bool = False,
) -> dict:
    """Shared z-score / TP / SL flags. Unknown keys are dropped per strategy."""
    raw: dict = {}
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


def _spread_kwargs_from_cli(
    *,
    hedge_ratio: str | None,
    base_notional: str | None,
    lookback: int | None,
    z_enter: str | None,
    z_exit: str | None,
    momentum: bool,
    take_profit: str | None = None,
    stop_loss: str | None = None,
    take_profit_pct: str | None = None,
    stop_loss_pct: str | None = None,
) -> dict:
    raw: dict = {}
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
    if take_profit_pct is not None:
        raw["take_profit_pct"] = Decimal(take_profit_pct)
    if stop_loss_pct is not None:
        raw["stop_loss_pct"] = Decimal(stop_loss_pct)
    if momentum:
        raw["mode"] = "momentum"
    return raw


async def cmd_backtest(
    *,
    strategy: str,
    ticker: str,
    data_dir: str | None = None,
    start: str | None = None,
    end: str | None = None,
    starting_cash: str = "1000",
    target_contracts: str | None = None,
    compare_baselines: bool = True,
    taker_fee: str | None = None,
    slippage_bps: str | None = None,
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
    Replay recorded JSONL through a research strategy.

    Never places live orders. Works with sparse fixtures when history is short.
    """
    root = Path(data_dir or config.DATA_DIR)
    if not root.exists():
        print(
            f"error: data dir {root} not found — run `record` / `backfill-funding` "
            "or pass --data-dir to a fixture (e.g. tests/fixtures/backtest_sparse)",
            file=sys.stderr,
        )
        return 1

    fill_cfg = _fill_cfg(taker_fee=taker_fee, slippage_bps=slippage_bps, data_dir=root)
    key = strategy.strip().lower().replace("-", "_")

    if key in MULTI_LEG_STRATEGIES:
        strat_kwargs = _spread_kwargs_from_cli(
            hedge_ratio=hedge_ratio,
            base_notional=base_notional,
            lookback=lookback,
            z_enter=z_enter,
            z_exit=z_exit,
            momentum=momentum,
            take_profit=take_profit,
            stop_loss=stop_loss,
            take_profit_pct=take_profit_pct,
            stop_loss_pct=stop_loss_pct,
        )
        if target_contracts is not None and "base_notional_usd" not in strat_kwargs:
            strat_kwargs["target_contracts"] = target_contracts
        try:
            strat = build_strategy(key, **strat_kwargs)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        report = run_multi_backtest_from_data_dir(
            root,
            strategy=strat,  # type: ignore[arg-type]
            start=start,
            end=end,
            starting_cash=starting_cash,
            fill_cfg=fill_cfg,
            spread_risk=SpreadRiskConfig(),
        )
        print(format_backtest_report(report))
        return 0

    strat_kwargs: dict = {"ticker": ticker}
    if target_contracts is not None:
        strat_kwargs["target_contracts"] = Decimal(target_contracts)
        strat_kwargs["quantity"] = target_contracts
    strat_kwargs.update(
        _signal_kwargs_from_cli(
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
    )
    strat_kwargs.setdefault("taker_fee_rate", fill_cfg.taker_fee_rate)

    names = [strategy]
    if compare_baselines and strategy not in ("flat", "buy_and_hold"):
        names.extend(["flat", "buy_and_hold"])

    reports = []
    for name in names:
        try:
            strat = build_strategy(name, **strat_kwargs)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        report = run_backtest_from_data_dir(
            root,
            strategy=strat,
            ticker=ticker,
            start=start,
            end=end,
            starting_cash=starting_cash,
            fill_cfg=fill_cfg,
        )
        reports.append(report)
        print(format_backtest_report(report))
        print()

    if len(reports) > 1:
        print("comparison")
        print(compare_reports(reports))
    return 0


async def cmd_validate_research(
    *,
    data_dir: str | None = None,
    ticker: str = "KXWTIFUTURE",
    starting_cash: str = "1000",
    live_risk_check: bool = False,
) -> int:
    """
    Exercise the hardened engine on recorded data / fixtures.

    Compares funding_carry vs flat / buy_and_hold; also runs brent_wti_spread
    when both-leg fixtures exist. Optional live /margin/risk cross-check.
    """
    root = Path(data_dir or config.DATA_DIR)
    if not root.exists():
        fixture = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "backtest_sparse"
        if fixture.exists() and data_dir is None:
            root = fixture
            print(f"note: {config.DATA_DIR} missing — using fixture {root}", flush=True)
        else:
            print(f"error: data dir {root} not found", file=sys.stderr)
            return 1

    result = run_research_validation(root, ticker=ticker, starting_cash=starting_cash)
    print(format_validation(result))

    if live_risk_check:
        from research.margin_model import cross_check_live_margin_risk

        creds = _load_creds()
        if isinstance(creds, int):
            print(
                "live-risk-check: credentials unavailable — documented mock assumptions only "
                "(see research.margin_model.MARGIN_ASSUMPTIONS)",
                flush=True,
            )
        else:
            note = await cross_check_live_margin_risk(creds, ticker=ticker)
            print(note)

    return 0 if result.ok else 1


async def cmd_paper(
    *,
    strategy: str,
    ticker: str,
    starting_cash: str = "1000",
    duration: float | None = None,
    data_dir: str | None = None,
    target_contracts: str | None = None,
    taker_fee: str | None = None,
    slippage_bps: str | None = None,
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
    Paper-trade a strategy against live WS. Simulated fills only — no create_order.
    """
    creds = _load_creds()
    if isinstance(creds, int):
        return creds

    key = strategy.strip().lower().replace("-", "_")
    fill_cfg = _fill_cfg(taker_fee=taker_fee, slippage_bps=slippage_bps)
    out = data_dir or str(Path(config.DATA_DIR) / "paper")

    if key in MULTI_LEG_STRATEGIES:
        strat_kwargs = _spread_kwargs_from_cli(
            hedge_ratio=hedge_ratio,
            base_notional=base_notional,
            lookback=lookback,
            z_enter=z_enter,
            z_exit=z_exit,
            momentum=momentum,
            take_profit=take_profit,
            stop_loss=stop_loss,
            take_profit_pct=take_profit_pct,
            stop_loss_pct=stop_loss_pct,
        )
        if target_contracts is not None and "base_notional_usd" not in strat_kwargs:
            strat_kwargs["target_contracts"] = target_contracts
        try:
            strat = build_strategy(key, **strat_kwargs)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        tickers = getattr(strat, "tickers", ("KXBRENTFUTURE", "KXWTIFUTURE"))
        print(
            f"paper {key} on {'+'.join(tickers)} starting_cash={starting_cash} "
            f"fee_source={fill_cfg.fee_source} "
            f"(SIMULATED fills only — never sends orders; kill-switch aware) → {out}",
            flush=True,
        )
        trader = MultiTickerPaperTrader(
            strat,
            creds,
            tickers=tickers,
            starting_cash=starting_cash,
            duration_seconds=duration,
            data_dir=out,
            fill_cfg=fill_cfg,
            spread_risk=SpreadRiskConfig(),
        )
        try:
            report = await trader.run()
        except MarginNotFoundError as exc:
            print(
                f"error: {exc} — energy unsuffixed tickers need KALSHI_ENV=production",
                file=sys.stderr,
            )
            return 1
        except KeyboardInterrupt:
            trader.request_stop()
            return 0
        print(format_backtest_report(report))
        return 0

    strat_kwargs: dict = {"ticker": ticker}
    if target_contracts is not None:
        strat_kwargs["target_contracts"] = Decimal(target_contracts)
        strat_kwargs["quantity"] = target_contracts
    strat_kwargs.update(
        _signal_kwargs_from_cli(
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
    )
    strat_kwargs.setdefault("taker_fee_rate", fill_cfg.taker_fee_rate)
    try:
        strat = build_strategy(strategy, **strat_kwargs)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(
        f"paper {strategy} on {ticker} starting_cash={starting_cash} "
        f"fee_source={fill_cfg.fee_source} "
        f"(SIMULATED fills only — never sends orders) → {out}",
        flush=True,
    )
    trader = PaperTrader(
        strat,
        creds,
        ticker=ticker,
        starting_cash=starting_cash,
        duration_seconds=duration,
        data_dir=out,
        fill_cfg=fill_cfg,
    )
    try:
        report = await trader.run()
    except MarginNotFoundError:
        print(
            f"error: unknown ticker {ticker!r} — energy unsuffixed tickers need "
            "KALSHI_ENV=production",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        trader.request_stop()
        return 0

    print(format_backtest_report(report))
    return 0
