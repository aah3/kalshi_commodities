"""Gated execution proofs. Dry-run by default; never sends live orders here."""

from energy.execution.phase4 import run_phase4_proof

__all__ = ["run_phase4_proof"]
