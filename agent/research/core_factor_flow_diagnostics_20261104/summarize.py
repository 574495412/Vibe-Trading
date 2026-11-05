"""Summarize fixed-notional fee-only event outcomes, preserving unknown dates."""
import hashlib
import json
from pathlib import Path

import pandas as pd


def summarize(root):
    events = pd.read_csv(root / "results/fee_only_events.csv")
    legs = pd.read_csv(root / "results/fee_only_legs.csv")
    summary = {}
    for factor, group in events.groupby("factor_id", sort=True):
        known = group[group.status == "fee_only_funding_unknown"]
        pnl = known.price_pnl_after_model_fees_excluding_funding
        selected = legs[legs.factor_id == factor].groupby("decision_utc").size()
        summary[factor] = {
            "scheduled_events": len(group), "fee_only_known_events": len(known),
            "mean": float(pnl.mean()) if len(pnl) else None,
            "median": float(pnl.median()) if len(pnl) else None,
            "worst": float(pnl.min()) if len(pnl) else None,
            "loss_events": int((pnl < 0).sum()),
            "signal_assets_min_max": [int(group.signal_assets.min()), int(group.signal_assets.max())],
            "selected_legs_min_max": [int(selected.min()), int(selected.max())] if len(selected) else None,
            "unknown_events": [{"decision_utc": r.decision_utc, "status": r.status,
                                "signal_assets": int(r.signal_assets)}
                               for r in group[group.status != "fee_only_funding_unknown"].itertuples()],
        }
    receipt = {"schema": "fee-only-event-summary.v1", "summary": summary,
               "events_sha256": hashlib.sha256((root / "results/fee_only_events.csv").read_bytes()).hexdigest(),
               "legs_sha256": hashlib.sha256((root / "results/fee_only_legs.csv").read_bytes()).hexdigest(),
               "warning": "Initial gross-one event PnL after model trading costs; funding, executable fills, margin, and continuous NAV are unknown. Historical universe and availability are uncertified."}
    return receipt


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    (root / "results/fee_only_summary.json").write_text(json.dumps(summarize(root), indent=2) + "\n")
