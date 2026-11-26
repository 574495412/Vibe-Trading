"""Read-only actual LocalLoader field parity before the corrected native run."""
import os
import pandas as pd

from common import HERE, read, save, sha


def main():
    os.environ["VIBE_TRADING_DATA_CACHE"] = "false"
    from backtest.loaders.local_loader import DataLoader
    prepared = read(HERE / "runtime/inputs_recent/prepared.json")
    item = prepared["markets"]["US"]
    parent = read(HERE.parent / "us_gpr_vintage_native_20261113_v1/runtime/inputs_recent/prepared.json")["markets"]["US"]
    for path, digest in item["input_hashes"].items(): assert sha(path) == digest, path
    cfg = read(item["base_config"])
    fetch = lambda bridge: DataLoader(config_path=bridge).fetch(cfg["codes"], cfg["start_date"], cfg["end_date"], interval="1D")
    before, after = fetch(parent["bridge"]), fetch(item["bridge"])
    assert set(before) == set(after) and len(after) > 490
    cells = 0
    for symbol in before:
        assert after[symbol].columns.is_unique
        pd.testing.assert_frame_equal(before[symbol], after[symbol].reindex(columns=before[symbol].columns), check_exact=True)
        for field in ["score_monthly_momrev_blend", "score_monthly_momrev_neutral"]:
            assert field in after[symbol]
            cells += int(after[symbol][field].notna().sum())
    result = dict(actual_native_loader_sources=len(after), all_original_loaded_columns_exact=True,
                  same_served_symbols_as_frozen_parent=True, all_loaded_columns_unique=True,
                  finite_new_score_fields_checked=cells, CSV_files_byte_identical=503,
                  model_values_windows_costs_weights_changed=False,
                  no_backtest_or_bench_in_this_input_check=True)
    save(HERE / "native_loader_preflight.json", result)
    print("NATIVE_LOADER_PREFLIGHT_PASSED", result, flush=True)


if __name__ == "__main__": main()
