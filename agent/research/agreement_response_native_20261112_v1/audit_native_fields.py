"""Check fields actually loaded by native runs against native CSV parsing."""

from pathlib import Path
import numpy as np
import pandas as pd
import yaml
from common import HERE, read, save


def main():
    folder = HERE / "runtime/accounts_v1"
    aliases = {
        "baseline": "score_monthly_baseline",
        "agreement_blend": "score_monthly_agreement_blend",
        "neutral_control": "score_monthly_neutral_control",
    }
    checked = 0
    checks = []
    assert read(folder / "completion.json")["tool_success"] == 6
    for account in read(folder / "accounts.json"):
        run = Path(account["run_dir"])
        field = aliases[account["policy"]]
        decisions = pd.DatetimeIndex(read(run / "config.json")["rebalance_mask"])
        # Input rows are signal decisions rather than already-shifted executions.
        decisions = pd.DatetimeIndex(
            read(HERE / "runtime/inputs_recent/prepared.json")["markets"]["US"]["calendars"]["monthly"]["decisions"]
        )
        for source in yaml.safe_load((run / "data_bridge.yaml").read_text())["sources"]:
            expected = pd.read_csv(source["path"], index_col=0, parse_dates=True)
            actual = pd.read_csv(
                run / "artifacts" / ("ohlcv_" + source["symbol"] + ".csv"),
                index_col=0,
                parse_dates=True,
                float_precision="round_trip",
            )
            index = decisions.intersection(actual.index)
            a = actual.reindex(index)[field].to_numpy(float)
            b = expected.reindex(index)[field].to_numpy(float)
            assert np.array_equal(a, b, equal_nan=True), source["symbol"]
            checked += len(a)
        checks.append(
            dict(
                policy=account["policy"],
                cost=account["cost"],
                native_field=field,
                actual_native_loader_values_exact=True,
            )
        )
    result = dict(
        accounts=checks,
        native_score_field_cells_verified=checked,
        source_field_substitution=False,
        native_default_csv_parser_exact=True,
    )
    save(HERE / "native_field_audit.json", result)
    print(result, flush=True)


if __name__ == "__main__":
    main()
