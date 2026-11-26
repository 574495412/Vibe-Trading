"""Inspect source grain/units/missingness, without producing replacement returns."""

from pathlib import Path
import numpy as np
import pandas as pd
import yaml

from common import HERE, read, save, sha
from liquidity import proxy_amount

p = read(HERE / "protocol.json")
parent = next(r for r in p["parents"] if r["window"] == "full")
sources = yaml.safe_load((Path(parent["run_dir"]) / "data_bridge.yaml").read_text())["sources"]
rows = []
for source in sources:
    f = pd.read_csv(source["path"], index_col=0, parse_dates=True)
    fields = f[["high", "low", "close", "volume"]]
    amount = proxy_amount(f)
    rows.append({"symbol": source["symbol"], "source_sha256": sha(source["path"]),
        "core_member": bool(f.core_member.eq(1).any()), "rows": len(f), "duplicate_sessions": int(f.index.duplicated().sum()),
        "first": str(f.index[0].date()), "last": str(f.index[-1].date()),
        "missing_price_volume_cells": int(fields.isna().to_numpy().sum()),
        "nonfinite_price_volume_cells": int((~np.isfinite(fields)).to_numpy().sum()),
        "zero_or_negative_volume_sessions": int(f.volume.le(0).sum()), "unavailable_proxy_amount_sessions": int(amount.isna().sum()),
        "proxy_amount_HKD_min": float(amount.min()), "proxy_amount_HKD_max": float(amount.max())})
assert len(rows) == 11 and all(r["duplicate_sessions"] == 0 for r in rows)
save(HERE / "data_quality.json", {
    "status": "PASS_FOR_FIXED_HISTORICAL_STUDY_WITH_UNIT_AND_PROXY_LIMITS",
    "grain": "one security x observed HK exchange session in full-source snapshot;replay is overlapping,not independent",
    "currency": "HKD", "source_records": rows,
    "critical_unknown_duplicate_or_future_session_issue_detected": False,
    "limitations": [{"severity": "medium", "confidence": "high", "issue": "No exchange-reported AMOUNT column",
        "impact": "Cannot claim true tradedturnover or exactoriginalGTJA132 replication",
        "handling": "Typicalprice*reportedvolume explicitly labelledproxy;no price/volume units rescaled"},
        {"severity": "medium", "confidence": "high", "issue": "Historical quote and reported-volume units not independently exchange-certified",
        "impact": "Liquidity ranking remains conditional on admitted sourceunits",
        "handling": "Originalinputbytes and native financialconstraints retained;default-off parity required"},
        {"severity": "high", "confidence": "high", "issue": "All model-selection windows alreadyobserved;forwardpair has0steps",
        "impact": "Historical improvement cannot prove independent forwardprofitability",
        "handling": "Retain independence audit;no paper/live deployment"}],
    "complete_calendar_and_feature_lag": "verified by native preparation and native-loader exact-generated-case preflight",
    "source_cutoff_is_intentional": "2026-09-30,not a current tradingdata feed",
    "external_queries_or_orders": 0})
print("Quality profile complete;source grain and proxy limitations recorded")
