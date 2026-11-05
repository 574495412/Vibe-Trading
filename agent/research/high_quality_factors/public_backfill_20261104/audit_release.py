"""Compare a newly downloaded release with fixed, pre-existing input gaps."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from download_release import BASE, ROOT, DEST, sha


def main():
    script_hash = sha(Path(__file__))
    manifest = json.loads((ROOT / "JOHNBRICK_DOWNLOAD_RECEIPT.json").read_text())
    inventory = json.loads((ROOT / "gap_inventory_receipt.json").read_text())
    bound = []
    for receipt_name in ("JOHNBRICK_DOWNLOAD_RECEIPT.json", "gap_inventory_receipt.json"):
        path = ROOT / receipt_name
        bound.append((path, sha(path)))
    for name, expected in inventory["source_sha256"].items():
        path = BASE / "data/sp500_20261031" / name
        if sha(path) != expected:
            raise ValueError(f"baseline hash mismatch: {path}")
        bound.append((path, expected))
    for a in manifest["assets"]:
        path = BASE / a["path"]
        if sha(path) != a["sha256"]:
            raise ValueError(f"release hash mismatch: {path}")
        bound.append((path, a["sha256"]))
    for a in inventory["outputs"].values():
        path = BASE / a["path"]
        if sha(path) != a["sha256"]:
            raise ValueError(f"inventory hash mismatch: {path}")
        bound.append((path, a["sha256"]))
    gaps = pd.read_csv(BASE / inventory["outputs"]["missing_open_pairs.csv"]["path"],
                       parse_dates=["signal_date", "next_session"])
    endpoints = pd.read_csv(BASE / inventory["outputs"]["missing_endpoint_pairs.csv"]["path"],
                            parse_dates=["signal_date", "lag21_date", "lag252_date"])
    dates = set(gaps.next_session)
    for col in ("signal_date", "lag21_date", "lag252_date"):
        dates.update(endpoints[col])
    labels = set(gaps.ticker) | set(endpoints.ticker)
    px = ds.dataset(DEST / "prices.parquet", format="parquet").to_table(
        columns=["ticker", "date", "open", "adj_close", "source"],
        filter=ds.field("date").isin(sorted(dates)) & ds.field("ticker").isin(sorted(labels))).to_pandas()
    if px.duplicated(["ticker", "date"]).any():
        raise ValueError("duplicate target price keys")
    new = px.rename(columns={"date": "next_session", "open": "new_open", "source": "new_source"})
    joined = gaps.merge(new.drop(columns="adj_close"), on=["ticker", "next_session"],
                        how="left", validate="many_to_one")
    joined["new_positive_open"] = np.isfinite(joined.new_open) & (joined.new_open > 0)
    for key in ("signal", "lag21", "lag252"):
        select = px[["ticker", "date", "adj_close", "source"]].rename(columns={
            "date": key + "_date", "adj_close": key + "_new_adj", "source": key + "_new_source"})
        endpoints = endpoints.merge(select, on=["ticker", key + "_date"], how="left", validate="many_to_one")
        value = endpoints[key + "_new_adj"]
        endpoints[key + "_new_positive"] = np.isfinite(value) & (value > 0)
    endpoints["all_three_now_positive"] = endpoints[[k + "_new_positive" for k in ("signal", "lag21", "lag252")]].all(axis=1)
    oldiv = pd.read_parquet(BASE / "data/sp500_20261031/membership_intervals.parquet")
    newiv = pd.read_parquet(DEST / "membership_intervals.parquet")
    def historical(iv):
        iv = iv.loc[(iv.start < pd.Timestamp("2026-01-01")) &
                    (iv.end.isna() | (iv.end >= pd.Timestamp("2004-01-01"))), ["ticker", "start", "end"]].copy()
        iv["end"] = iv.end.fillna(pd.Timestamp("2026-01-01")).clip(upper=pd.Timestamp("2026-01-01"))
        return iv.sort_values(["ticker", "start", "end"]).reset_index(drop=True)
    outdir = BASE / "data/public_backfill_20261104/johnbrick_audit"
    outdir.mkdir(exist_ok=True)
    outputs = {}
    for name, frame in (("open_gap_comparison.csv", joined), ("endpoint_gap_comparison.csv", endpoints)):
        path = outdir / name
        frame.to_csv(path, index=False, date_format="%Y-%m-%d")
        outputs[name] = {"path": str(path.relative_to(BASE)), "rows": len(frame), "sha256": sha(path)}
    summary = {
        "status": "NOT_ADMITTED_DATA_COVERAGE_ONLY",
        "script_sha256": script_hash,
        "inventory_receipt_sha256": sha(ROOT / "gap_inventory_receipt.json"),
        "baseline_source_sha256": inventory["source_sha256"],
        "new_price_rows": pq.ParquetFile(DEST / "prices.parquet").metadata.num_rows,
        "old_price_rows": pq.ParquetFile(BASE / "data/sp500_20261031/prices.parquet").metadata.num_rows,
        "historical_membership_intervals_unchanged_2004_2025": historical(oldiv).equals(historical(newiv)),
        "original_missing_open_pairs": len(joined),
        "same_label_date_positive_open_in_new_release": int(joined.new_positive_open.sum()),
        "still_missing_positive_open": int((~joined.new_positive_open).sum()),
        "original_incomplete_endpoint_pairs": len(endpoints),
        "all_three_endpoints_now_positive": int(endpoints.all_three_now_positive.sum()),
        "new_release_sha256": {a["name"]: a["sha256"] for a in manifest["assets"]},
        "outputs": outputs,
        "limitations": ["Same-label joins do not prove permanent security identity.",
                        "Future open coverage is not a signal filter or executable-price validation.",
                        "New row count is a snapshot total, not a count of repaired historical gaps.",
                        "No factor or return was evaluated; original inputs remain intact."]}
    for path, expected in bound:
        if sha(path) != expected:
            raise ValueError(f"input changed during audit: {path}")
    if sha(Path(__file__)) != script_hash:
        raise ValueError("audit script changed during run")
    (ROOT / "JOHNBRICK_AUDIT_RECEIPT.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in {"new_release_sha256", "outputs", "limitations"}}, indent=2))


if __name__ == "__main__":
    main()
