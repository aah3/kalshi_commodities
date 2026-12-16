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
from research.paper import PaperTrader
from research.reports import compare_reports, format_backtest_report
from research.strategies import build_strategy
from research.types import FillModelConfig, RiskConfig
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
    strat_kwargs: dict = {"ticker": ticker}
    if target_contracts is not None:
        strat_kwargs["target_contracts"] = Decimal(target_contracts)
        strat_kwargs["quantity"] = target_contracts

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

    Compares funding_carry vs flat / buy_and_hold; asserts sparse/weekend safety.
    Optional live /margin/risk cross-check when credentials exist.
    """
    root = Path(data_dir or config.DATA_DIR)
    if not root.exists():
        # Prefer fixture when prod data missing (CI / fresh clone).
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
) -> int:
    """
    Paper-trade a strategy against live WS. Simulated fills only — no create_order.
    """
    creds = _load_creds()
    if isinstance(creds, int):
        return creds

    strat_kwargs: dict = {"ticker": ticker}
    if target_contracts is not None:
        strat_kwargs["target_contracts"] = Decimal(target_contracts)
        strat_kwargs["quantity"] = target_contracts
    try:
        strat = build_strategy(strategy, **strat_kwargs)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    fill_cfg = _fill_cfg(taker_fee=taker_fee, slippage_bps=slippage_bps)
    out = data_dir or str(Path(config.DATA_DIR) / "paper")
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
