"""Inspect native factor artifacts and independently sample rank IC calculations."""

import argparse

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from common import HERE, read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    records = read(out / "factor_receipts.json")
    prepared = read(out / "prepared.json")
    for path, digest in prepared["source_and_input_hashes"].items():
        assert sha(path) == digest
    checks, cell_count, sample_count = [], 0, 0
    calendars = {}
    for market in prepared["markets"]:
        path = HERE.parent / "high52_momentum_native_20261106_v1/inputs" / market / "total_return.csv"
        calendars[market] = pd.read_csv(path, usecols=[0], parse_dates=[0]).iloc[:, 0]
    for row in records:
        folder = out / row["market"] / str(row["horizon"]) / f"offset_{row['offset']}" / row["split"]
        factor_file, return_file = folder / (row["factor"] + ".csv"), folder / "returns.csv"
        assert sha(factor_file) == row["factor_sha256"] and sha(return_file) == row["return_sha256"]
        factor = pd.read_csv(factor_file, index_col=0, parse_dates=True)
        returns = pd.read_csv(return_file, index_col=0, parse_dates=True)
        assert factor.index.equals(returns.index) and factor.columns.equals(returns.columns)
        assert factor.notna().equals(returns.notna())
        assert int(returns.notna().sum().sum()) == row["label_cells"]
        positions = pd.DatetimeIndex(calendars[row["market"]]).get_indexer(factor.index)
        assert (positions >= 0).all()
        assert (np.diff(positions) >= row["horizon"]).all()
        result = row["result"]
        if result["status"] != "ok":
            assert factor.empty or factor.notna().sum(axis=1).lt(5).all()
            continue
        artifacts = folder / "artifacts/factor" / row["factor"]
        ic = pd.read_csv(artifacts / "ic_series.csv", index_col=0, parse_dates=True).iloc[:, 0]
        summary = read(artifacts / "ic_summary.json")
        assert len(ic) == summary["ic_count"] == result["ic_count"]
        assert abs(float(ic.mean()) - summary["ic_mean"]) < 5.1e-7
        assert abs(float((ic > 0).mean()) - summary["ic_positive_ratio"]) < 5.1e-5
        groups = pd.read_csv(artifacts / "group_equity.csv", index_col=0, parse_dates=True)
        for name in groups:
            assert abs(float(groups[name].iloc[-1]) - result["group_final_equity"][name]) < 5.1e-5
        chosen = sorted({0, len(ic) - 1})
        for position in chosen:
            date = ic.index[position]
            mask = factor.loc[date].notna() & returns.loc[date].notna()
            measured = spearmanr(factor.loc[date, mask].to_numpy(), returns.loc[date, mask].to_numpy()).statistic
            assert abs(measured - float(ic.loc[date])) < 1e-9
            sample_count += 1
        checks.append({"market": row["market"], "horizon": row["horizon"], "offset": row["offset"],
                       "split": row["split"], "factor": row["factor"], "ic_rows": len(ic)})
        cell_count += factor.size
    receipt = {"native_requests": len(records), "successful_artifacts": len(checks),
               "insufficient_preserved": len(records) - len(checks), "factor_cells_inspected": cell_count,
               "independent_scipy_ic_samples": sample_count, "nonoverlap_verified": True,
               "all_axes_and_input_hashes_verified": True, "checks": checks}
    save(out / "diagnostic_verification.json", receipt)
    save(HERE / "diagnostic_verification.json", {k: v for k, v in receipt.items() if k != "checks"})
    print({k: v for k, v in receipt.items() if k != "checks"})


if __name__ == "__main__":
    main()
