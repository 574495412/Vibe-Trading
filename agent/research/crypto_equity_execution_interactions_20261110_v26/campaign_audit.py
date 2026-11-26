"""Reuse prior immutable native-evidence verification; no simulated execution."""
from collections import defaultdict
from pathlib import Path
import json
import pandas as pd
from common import read

def audit_campaign(row, result):
    run = Path(row["run_dir"])
    report = read(run / "artifacts/campaigns.json")
    metrics = pd.read_csv(run / "artifacts/metrics.csv").iloc[0]
    for k, v in report["metrics"].items():
        assert pd.isna(metrics[k]) if v is None else abs(metrics[k] - v) < 1e-10, (row["key"], k)
    if not report["metrics"]["campaign_evidence_complete"]:
        return {"stats": report["metrics"], "diagnostics": report["diagnostics"], "independent_check": "UNKNOWN"}
    # The study is fully liquidated; native open evidence cannot be hidden.
    assert report["metrics"]["open_campaign_count"] == 0
    csv = pd.read_csv(run / "artifacts/trades.csv")
    assert len(csv) % 2 == 0
    groups = {}
    for i in range(0, len(csv), 2):
        entry, exit = csv.iloc[i], csv.iloc[i + 1]
        assert entry.event == "entry" and exit.event == "exit" and entry.code == exit.code
        key = entry.code, 1 if entry.side == "buy" else -1, str(pd.Timestamp(entry.timestamp))
        groups[key] = groups.get(key, 0.0) + exit.net_pnl
    native = {(x["symbol"], x["direction"], str(pd.Timestamp(x["entry_time"]))): x for x in report["campaigns"]}
    assert set(groups) == set(native) and len(groups) == report["metrics"]["closed_campaign_count"]
    fills = [json.loads(x) for x in (run / "artifacts/fills.jsonl").read_text().splitlines()]
    indices = []
    for key, pnl in groups.items():
        episode = native[key]
        assert episode["complete"] and abs(pnl - episode["net_realized_trading_pnl"]) < 1e-7
        fee = sum(fills[i]["fee"] for i in episode["fill_indices"])
        assert abs(fee - episode["allocated_commission"]) < 1e-7
        assert (
            fills[episode["fill_indices"][0]]["action"] == "open"
            and fills[episode["fill_indices"][-1]]["action"] == "close"
        )
        indices += episode["fill_indices"]
    assert sorted(indices) == list(range(len(fills)))
    values = list(groups.values())
    wr = sum(v > 0 for v in values) / len(values)
    assert abs(wr - report["metrics"]["net_campaign_win_rate"]) < 1e-12
    assert abs(sum(values) - metrics.net_closed_trade_pnl) < 1e-7
    return {
        "stats": report["metrics"],
        "diagnostics": report["diagnostics"],
        "independent_check": "PASS",
        "all_actual_fills_owned_once": True,
        "nontrade_cash_NAV_difference": result["absolute_profit"] - sum(values),
    }
