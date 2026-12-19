"""Paper routed book. Never sends live orders."""

from energy.paper.briefing import build_briefing
from energy.paper.replay import replay_paper_book

__all__ = ["build_briefing", "replay_paper_book"]
