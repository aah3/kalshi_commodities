"""Capture and restore in-memory strategy fields used by paper and live runners."""

from __future__ import annotations

from decimal import Decimal
from typing import Any


def capture_strategy_state(strategy: Any) -> dict[str, Any]:
    """Snapshot side, entry, z, TP/SL, history, and bar buckets."""
    s = strategy
    out: dict[str, Any] = {}
    if hasattr(s, "_side"):
        out["side"] = int(getattr(s, "_side") or 0)
        hist = getattr(s, "_history", None)
        if hist is not None:
            out["history"] = [float(x) for x in hist]
    if hasattr(s, "_entered_for_funding_time"):
        est = getattr(s, "_last_estimate", None)
        out["last_estimate"] = format(est, "f") if est is not None else None
        out["entered_for_funding_time"] = getattr(s, "_entered_for_funding_time", None)
        out["post_funding_flat_pending"] = bool(getattr(s, "_post_funding_flat_pending", False))
    if hasattr(s, "_entry_price"):
        ep = getattr(s, "_entry_price")
        out["entry_price"] = format(ep, "f") if isinstance(ep, Decimal) else None
    if hasattr(s, "_entry_z"):
        ez = getattr(s, "_entry_z")
        out["entry_z"] = format(ez, "f") if isinstance(ez, Decimal) else None
    if hasattr(s, "_zscore"):
        current = s._zscore()
        out["current_z"] = format(current, "f") if isinstance(current, Decimal) else None
    if hasattr(s, "_tp_pct"):
        tp_pct = getattr(s, "_tp_pct")
        sl_pct = getattr(s, "_sl_pct", None)
        out["tp_pct"] = format(tp_pct, "f") if isinstance(tp_pct, Decimal) else None
        out["sl_pct"] = format(sl_pct, "f") if isinstance(sl_pct, Decimal) else None
    if hasattr(s, "_block_reentry"):
        out["block_reentry"] = bool(s._block_reentry)
    if hasattr(s, "_active_take_profit"):
        tp = getattr(s, "_active_take_profit")
        sl = getattr(s, "_active_stop_loss")
        vol = getattr(s, "_entry_vol", None)
        out["active_take_profit"] = format(tp, "f") if isinstance(tp, Decimal) else None
        out["active_stop_loss"] = format(sl, "f") if isinstance(sl, Decimal) else None
        out["tp_source"] = getattr(s, "_tp_source", None)
        out["sl_source"] = getattr(s, "_sl_source", None)
        out["entry_vol"] = format(vol, "f") if isinstance(vol, Decimal) else None
    if hasattr(s, "_entry_spread"):
        out["entry_spread"] = _dec_text(getattr(s, "_entry_spread"))
        out["unrealized_spread_pnl"] = _dec_text(getattr(s, "_unrealized_spread_pnl", None))
        out["spread_notional"] = _dec_text(getattr(s, "_spread_notional", None))
        out["qty_brent"] = _dec_text(getattr(s, "_qty_brent", None))
        out["qty_wti"] = _dec_text(getattr(s, "_qty_wti", None))
        out["entry_mark_brent"] = _dec_text(getattr(s, "_entry_mark_brent", None))
        out["entry_mark_wti"] = _dec_text(getattr(s, "_entry_mark_wti", None))
        out["bar_bucket"] = getattr(s, "_bar_bucket", None)
        out["blocked_bucket"] = getattr(s, "_blocked_bucket", None)
    if "bar_bucket" not in out and hasattr(s, "_bar_bucket"):
        out["bar_bucket"] = getattr(s, "_bar_bucket", None)
    if "blocked_bucket" not in out and hasattr(s, "_blocked_bucket"):
        out["blocked_bucket"] = getattr(s, "_blocked_bucket", None)
    minute_closes = getattr(s, "_minute_closes", None)
    if minute_closes is not None:
        out["minute_closes"] = [
            [int(bucket), format(px, "f") if isinstance(px, Decimal) else str(px)]
            for bucket, px in minute_closes
        ]
    return out


def restore_strategy_state(strategy: Any, data: dict[str, Any]) -> None:
    """Apply a snapshot from ``capture_strategy_state``. Missing keys are left alone."""
    if not data:
        return
    s = strategy
    if "side" in data and hasattr(s, "_side"):
        s._side = int(data["side"])
        hist = getattr(s, "_history", None)
        if hist is not None and data.get("history"):
            hist.clear()
            for x in data["history"]:
                hist.append(float(x))
    if hasattr(s, "_entered_for_funding_time"):
        raw = data.get("last_estimate")
        s._last_estimate = Decimal(str(raw)) if raw not in (None, "") else None
        s._entered_for_funding_time = data.get("entered_for_funding_time")
        s._post_funding_flat_pending = bool(data.get("post_funding_flat_pending"))
    if hasattr(s, "_entry_price") and "entry_price" in data:
        raw_ep = data.get("entry_price")
        s._entry_price = Decimal(str(raw_ep)) if raw_ep not in (None, "") else None
    if hasattr(s, "_entry_z") and "entry_z" in data:
        raw_ez = data.get("entry_z")
        s._entry_z = Decimal(str(raw_ez)) if raw_ez not in (None, "") else None
    if hasattr(s, "_tp_pct") and ("tp_pct" in data or "sl_pct" in data):
        raw_tp_pct = data.get("tp_pct")
        raw_sl_pct = data.get("sl_pct")
        s._tp_pct = Decimal(str(raw_tp_pct)) if raw_tp_pct not in (None, "") else None
        s._sl_pct = Decimal(str(raw_sl_pct)) if raw_sl_pct not in (None, "") else None
    if hasattr(s, "_block_reentry") and "block_reentry" in data:
        s._block_reentry = bool(data["block_reentry"])
    if hasattr(s, "_active_take_profit") and "active_take_profit" in data:
        raw_tp = data.get("active_take_profit")
        raw_sl = data.get("active_stop_loss")
        raw_vol = data.get("entry_vol")
        s._active_take_profit = Decimal(str(raw_tp)) if raw_tp not in (None, "") else None
        s._active_stop_loss = Decimal(str(raw_sl)) if raw_sl not in (None, "") else None
        s._tp_source = data.get("tp_source")
        s._sl_source = data.get("sl_source")
        s._entry_vol = Decimal(str(raw_vol)) if raw_vol not in (None, "") else None
    if hasattr(s, "_entry_spread") and "entry_spread" in data:
        s._entry_spread = _parse_opt_dec(data.get("entry_spread"))
        s._unrealized_spread_pnl = _parse_opt_dec(data.get("unrealized_spread_pnl"))
        s._spread_notional = _parse_opt_dec(data.get("spread_notional"))
        s._qty_brent = _parse_opt_dec(data.get("qty_brent"))
        s._qty_wti = _parse_opt_dec(data.get("qty_wti"))
        s._entry_mark_brent = _parse_opt_dec(data.get("entry_mark_brent"))
        s._entry_mark_wti = _parse_opt_dec(data.get("entry_mark_wti"))
        raw_bar = data.get("bar_bucket")
        raw_block = data.get("blocked_bucket")
        s._bar_bucket = int(raw_bar) if raw_bar not in (None, "") else None
        s._blocked_bucket = int(raw_block) if raw_block not in (None, "") else None
    elif hasattr(s, "_bar_bucket") or hasattr(s, "_blocked_bucket"):
        if hasattr(s, "_bar_bucket") and "bar_bucket" in data:
            raw_bar = data.get("bar_bucket")
            s._bar_bucket = int(raw_bar) if raw_bar not in (None, "") else None
        if hasattr(s, "_blocked_bucket") and "blocked_bucket" in data:
            raw_block = data.get("blocked_bucket")
            s._blocked_bucket = int(raw_block) if raw_block not in (None, "") else None
    minute_closes = getattr(s, "_minute_closes", None)
    if minute_closes is not None and data.get("minute_closes"):
        minute_closes.clear()
        for item in data["minute_closes"]:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                continue
            try:
                minute_closes.append((int(item[0]), Decimal(str(item[1]))))
            except Exception:
                continue


def _dec_text(value: Any) -> str | None:
    return format(value, "f") if isinstance(value, Decimal) else None


def _parse_opt_dec(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    return Decimal(str(value))
