"""Complete-position trading statistics from native immutable execution evidence.

An open-to-close position lifecycle counts once, regardless of scale-ins and
partial reductions. This module never creates orders, prices, cash or returns.
Non-trading cash flows remain in account NAV, not attributed trading P&L here.
"""

from __future__ import annotations

from collections import defaultdict
import math
from typing import Any, Sequence

import pandas as pd

from backtest.models import FillRecord, TradeRecord


def campaign_report(
    trades: Sequence[TradeRecord],
    fills: Sequence[FillRecord] | None,
) -> dict[str, Any]:
    """Aggregate auditable flat-to-flat campaigns; never assume a partial is flat.

    First-entry timestamps are preserved by the native compressed-position
    engine. Corporate child positions without an opening execution, ambiguous
    same-clock reopenings, or missing fee evidence deliberately fail attribution.
    Includes forced terminal/liquidation closes in completed campaign statistics.
    """
    diagnostics: list[str] = []
    episodes: list[dict[str, Any]] = []
    active: dict[tuple[str, int], dict[str, Any]] = {}
    by_key: dict[tuple[str, int, str], list[dict[str, Any]]] = defaultdict(list)
    unclassified = 0
    if fills is None:
        diagnostics.append("missing_fill_evidence")
    previous = None
    for index, fill in enumerate(fills or ()):
        ts = pd.Timestamp(fill.timestamp)
        quantity, fee = float(fill.signed_quantity), float(fill.fee)
        if pd.isna(ts) or not math.isfinite(quantity) or quantity == 0 or not math.isfinite(fee) or fee < 0:
            diagnostics.append(f"invalid_fill:{index}")
            continue
        if previous is not None and ts < previous:
            diagnostics.append(f"out_of_order_fill:{index}")
        previous = ts
        if fill.action not in {"open", "increase", "reduce", "close"}:
            diagnostics.append(f"unsupported_fill_action:{index}:{fill.action}")
            continue
        direction = (1 if quantity > 0 else -1) * (-1 if fill.action in {"reduce", "close"} else 1)
        position_key = (fill.symbol, direction)
        if fill.action == "open":
            if position_key in active:
                diagnostics.append(f"overlapping_open:{index}")
                continue
            episode = {
                "symbol": fill.symbol,
                "direction": direction,
                "entry_time": ts,
                "exit_time": None,
                "fees": 0.0,
                "fill_indices": [],
                "trade_indices": [],
                "gross_pnl": 0.0,
                "allocated_commission": 0.0,
                "close_reason": None,
            }
            active[position_key] = episode
            episodes.append(episode)
            by_key[(fill.symbol, direction, ts.isoformat())].append(episode)
        episode = active.get(position_key)
        if episode is None:
            diagnostics.append(f"orphan_fill:{index}")
            continue
        episode["fees"] += fee
        episode["fill_indices"].append(index)
        if fill.action == "close":
            episode["exit_time"] = ts
            episode["close_reason"] = fill.reason
            del active[position_key]
    for index, trade in enumerate(trades):
        entry, end = pd.Timestamp(trade.entry_time), pd.Timestamp(trade.exit_time)
        if (
            pd.isna(entry)
            or pd.isna(end)
            or end < entry
            or trade.direction not in {-1, 1}
            or not math.isfinite(trade.pnl)
            or not math.isfinite(trade.commission)
            or trade.commission < 0
        ):
            diagnostics.append(f"invalid_trade:{index}")
            unclassified += 1
            continue
        matches = by_key.get((trade.symbol, trade.direction, entry.isoformat()), [])
        if len(matches) != 1:
            diagnostics.append(f"ambiguous_or_unopened_trade:{index}")
            unclassified += 1
            continue
        episode = matches[0]
        if episode["exit_time"] is not None and end > episode["exit_time"]:
            diagnostics.append(f"trade_after_campaign_close:{index}")
            unclassified += 1
            continue
        episode["trade_indices"].append(index)
        episode["gross_pnl"] += float(trade.pnl)
        episode["allocated_commission"] += float(trade.commission)
    completed = []
    rows = []
    for ordinal, episode in enumerate(episodes):
        closed = episode["exit_time"] is not None
        if closed:
            indices = episode["trade_indices"]
            if not indices or max(pd.Timestamp(trades[i].exit_time) for i in indices) != episode["exit_time"]:
                diagnostics.append(f"unmatched_final_close:{ordinal}")
            if not math.isclose(episode["fees"], episode["allocated_commission"], rel_tol=1e-10, abs_tol=1e-7):
                diagnostics.append(f"unmatched_campaign_fees:{ordinal}")
            completed.append(episode)
        rows.append(
            {
                **episode,
                "entry_time": episode["entry_time"].isoformat(),
                "exit_time": episode["exit_time"].isoformat() if closed else None,
                "complete": closed,
                "net_realized_trading_pnl": episode["gross_pnl"] - episode["allocated_commission"],
            }
        )
    complete_evidence = not diagnostics
    pnl = [e["gross_pnl"] - e["allocated_commission"] for e in completed]
    wins, losses = [x for x in pnl if x > 0], [x for x in pnl if x < 0]
    metrics = {
        "campaign_evidence_complete": int(complete_evidence),
        "closed_campaign_count": len(completed) if fills is not None else None,
        "open_campaign_count": len(active) if fills is not None else None,
        "campaign_unclassified_trade_count": unclassified,
        "campaign_terminal_count": sum(e["close_reason"] == "end_of_backtest" for e in completed),
        "net_campaign_win_rate": len(wins) / len(pnl) if complete_evidence and pnl else None,
        "net_campaign_profit_factor": sum(wins) / -sum(losses) if complete_evidence and losses else None,
        "net_campaign_closed_pnl": float(sum(pnl)) if complete_evidence else None,
    }
    return {
        "schema": "native-position-campaign.v1",
        "metrics": metrics,
        "campaigns": rows,
        "diagnostics": diagnostics,
        "includes_forced_closes": True,
        "scope": "trading price P&L after allocated fees; execution slippage already included; dividends/funding/financing remain in account NAV",
        "qualification_requires_no_open_campaigns": True,
    }
