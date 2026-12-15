"""
Read-only market-data recording for margin futures (no orders, no strategy).

Persists WS book/ticker, trades, market snapshots, funding, risk parameters,
and fee tiers (when auth allows) to append-only daily JSONL under a data dir.
"""

from recording.reader import RecordReader, iter_records
from recording.schema import SCHEMA_VERSION

__all__ = ["SCHEMA_VERSION", "RecordReader", "iter_records"]
