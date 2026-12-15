"""
Phase 5 research: backtest + paper trading only.

Strategy code in this package must **never** send real orders.
Do not import ``margin.trading`` or call ``MarginClient.create_order``.
"""

from research.types import BacktestReport, StrategyIntent

__all__ = ["BacktestReport", "StrategyIntent"]
