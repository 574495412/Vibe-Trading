"""Restore reported volume only, with identity/date/provider-price reconciliation."""

import os
from pathlib import Path
import numpy as np
import pandas as pd
from common import HERE, V2, read, save, sha

STRONG = HERE.parent / "topk_dropout_native_20261106_v1/runtime/acceleration_filing_v1"
RAW = HERE.parent / "broad_price_units_20261105_v1"


def main():
    import yaml

    p = read(HERE / "protocol.json")
    for f, d in {**p["input_hashes"], **p["source_hashes"], **p["protected_hashes"]}.items():
        assert sha(f) == d, f
    out = HERE / "runtime/inputs_v1"
    out.mkdir(parents=True, exist_ok=False)
    original = read(STRONG / "accounts.json")[0]
    run = Path(original["run_dir"])
    bridge = yaml.safe_load((run / "data_bridge.yaml").read_text())
    nominal = pd.read_parquet(RAW / "nominal_price_candidates.parquet")
    nominal["date"] = pd.to_datetime(nominal.date)
    release = pd.read_parquet(RAW / "release_subset.parquet")
    release["date"] = pd.to_datetime(release.date)
    assert not release.duplicated(["ticker", "date"]).any()
    sources = []
    checks = []
    hashes = {}
    frames = {}
    for source in bridge["sources"]:
        symbol = source["symbol"]
        old = pd.read_csv(source["path"], index_col=0, parse_dates=True)
        f = old.copy()
        s = symbol.removesuffix(".US")
        n = nominal.loc[nominal.historical_symbol.eq(s)].set_index("date")
        if len(n):
            assert n.package_label.nunique() == 1 and not n.index.duplicated().any()
            label = n.package_label.iloc[0]
            raw = release.loc[release.ticker.eq(label)].set_index("date")
            n = n.reindex(f.index)
            raw = raw.reindex(f.index)
            known = f[["open", "high", "low", "close"]].notna().all(axis=1)
            assert raw.loc[known, ["open", "high", "low", "close", "volume"]].notna().all().all(), symbol
            for field in ["open", "high", "low", "close"]:
                np.testing.assert_allclose(
                    raw.loc[known, field], pd.to_numeric(n.loc[known, "provider_" + field]), rtol=1e-12, atol=1e-9
                )
                np.testing.assert_allclose(
                    f.loc[known, field],
                    pd.to_numeric(n.loc[known, "nominal_candidate_" + field]),
                    rtol=1e-12,
                    atol=1e-8,
                )
            volume = pd.to_numeric(raw.volume, errors="coerce")
            assert volume.dropna().ge(0).all() and np.isfinite(volume.dropna()).all()
            f["volume"] = volume
            provenance = (
                "pinned release reported volume, unchanged units;no split-volume transformation or invented values"
            )
        else:
            label = s
            provenance = "retain existing child/security observed source volume; missing remains missing"
        pd.testing.assert_frame_equal(f.drop(columns="volume"), old.drop(columns="volume"))
        folder = out / "US"
        folder.mkdir(exist_ok=True)
        path = folder / (symbol + ".csv")
        f.to_csv(path, index_label="date")
        hashes[str(path)] = sha(path)
        frames[symbol] = f
        sources.append({**source, "path": str(path)})
        checks.append(
            {
                "symbol": symbol,
                "package_label": label,
                "rows": len(f),
                "observed_positive_volume": int(f.volume.gt(0).sum()),
                "missing_volume": int(f.volume.isna().sum()),
                "zero_volume": int(f.volume.eq(0).sum()),
                "provenance": provenance,
            }
        )
    # Check old actual fills against reported volume; this is diagnostic, not a new return calculation.
    capacity = []
    for row in read(STRONG / "accounts.json"):
        fills = [
            __import__("json").loads(x)
            for x in (Path(row["run_dir"]) / "artifacts/fills.jsonl").read_text().splitlines()
        ]
        used = {}
        issues = []
        peak = 0.0
        for fill in fills:
            s = fill["symbol"]
            day = pd.Timestamp(fill["timestamp"][:10])
            f = frames[s]
            i = f.index.get_loc(day)
            previous = float(f.volume.iloc[i - 1]) if i else float("nan")
            key = (s, str(day.date()))
            used[key] = used.get(key, 0) + abs(fill["signed_quantity"])
            ratio = used[key] / previous if np.isfinite(previous) and previous > 0 else None
            if ratio is not None:
                peak = max(peak, ratio)
            if ratio is None or ratio > 0.001 or not f.loc[day, "volume"] > 0:
                issues.append({"symbol": s, "date": str(day.date()), "ratio": ratio})
        capacity.append(
            {
                "key": row["key"],
                "fills": len(fills),
                "maximum_reported_previous_volume_fraction": peak,
                "issues": issues,
            }
        )
    import yaml

    (out / "US/data_bridge.yaml").write_text(yaml.safe_dump({"sources": sources}))
    hashes[str(out / "US/data_bridge.yaml")] = sha(out / "US/data_bridge.yaml")
    folder = out / "benchmarks"
    folder.mkdir()
    for symbol, file in p["benchmark_inputs"].items():
        f = pd.read_csv(file, index_col=0, parse_dates=True)
        f["allocation_weight"] = 1.0
        path = folder / (symbol + ".csv")
        f.to_csv(path, index_label="date")
        hashes[str(path)] = sha(path)
    # HK reuses exact admitted parent features; fixed reference receipts stay historical.
    hk = read(V2 / "runtime/inputs_v2/prepared.json")["markets"]["HK"]
    local_hk = {}
    for window, prep in hk.items():
        inputs = {}
        folder = out / "HK" / window
        folder.mkdir(parents=True)
        for s, file in prep["inputs"].items():
            path = folder / (s + ".csv")
            os.link(file, path)
            inputs[s] = str(path)
            hashes[str(path)] = sha(path)
        local_hk[window] = {**prep, "inputs": inputs}
    save(
        HERE / "volume_admission.json",
        {
            "securities": checks,
            "parent_fill_capacity": capacity,
            "nonvolume_columns_unchanged": True,
            "price_volume_unit_relation": "reported provider units;not independently exchange-certified",
            "volume_normalization_performed": False,
            "no_security_removed": True,
            "orders": 0,
            "deployment_qualified": False,
        },
    )
    save(
        out / "prepared.json",
        {
            "protocol_sha256": sha(HERE / "protocol.json"),
            "input_hashes": hashes,
            "US_bridge": str(out / "US/data_bridge.yaml"),
            "US_codes": sorted(frames),
            "HK": local_hk,
            "volume_admission_sha256": sha(HERE / "volume_admission.json"),
        },
    )
    print(
        "PREPARED",
        len(frames),
        "US securities;prior fill capacity issues",
        sum(len(x["issues"]) for x in capacity),
        flush=True,
    )


if __name__ == "__main__":
    main()
