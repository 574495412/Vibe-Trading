"""Independent scalar input checks;does not simulate hypothetical positions."""

import csv
import math
from pathlib import Path
import statistics

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import yaml

from common import HERE, read, save, sha


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision="round_trip")


def main():
    protocol = read(HERE / "protocol.json")
    price = panel(protocol["unit_price_path"])
    blocked = panel(protocol["nonordinary_path"])
    scores = panel(HERE / "runtime/inputs_recent/source_scores.csv")
    rsi = panel(HERE / "runtime/inputs_recent/source_rsi3.csv")
    gates = panel(HERE / "runtime/inputs_recent/market_allowed.csv").iloc[:, 0]
    raw = (
        ds.dataset(protocol["nominal_path"])
        .to_table(
            columns=["historical_symbol", "date", "nominal_candidate_close"],
            filter=ds.field("historical_symbol").isin([s[:-3] for s in scores.columns]),
        )
        .to_pandas()
    )
    nominal = {
        (r.historical_symbol + ".US", pd.Timestamp(r.date)): float(r.nominal_candidate_close) for r in raw.itertuples()
    }
    checks = known = 0
    for symbol in scores:
        previous = None
        up = down = 0.0
        count = 0
        for i, (day, p) in enumerate(price[symbol].items()):
            if not math.isfinite(p) or p <= 0:
                previous = None
                count = 0
            else:
                if previous is None or blocked.at[day, symbol]:
                    up = down = 0.0
                    count = 1
                else:
                    d = p - previous
                    up = 0.5 * up + 0.5 * max(d, 0.0)
                    down = 0.5 * down + 0.5 * max(-d, 0.0)
                    count += 1
                previous = p
            if day not in scores.index:
                continue
            n = nominal.get((symbol, day), float("nan"))
            eligible = count >= 201 and math.isfinite(n) and n >= 5.0
            a, b = scores.at[day, symbol], rsi.at[day, symbol]
            if eligible:
                assert math.isfinite(a) and math.isfinite(b)
                assert abs(a - math.log(p / price[symbol].iloc[i - 200]) / 200.0) < 1e-14
                assert abs(b - (100.0 - 100.0 / (1.0 + up / max(1e-10, down)))) < 1e-10
                known += 1
            else:
                assert pd.isna(a) and pd.isna(b)
            checks += 1
    spy = panel(protocol["spy_path"]).close.reindex(price.index)
    for day, value in gates.items():
        end = price.index.get_loc(day)
        history = spy.iloc[end - 199 : end + 1].to_list()
        assert len(history) == 200 and all(math.isfinite(p) and p > 0 for p in history)
        assert bool(value) == (spy.at[day] > 0.98 * statistics.fmean(history))
    prepared = read(HERE / "runtime/inputs_recent/prepared.json")["markets"]["US"]
    csv_values = preserved = 0
    old = read(protocol["parent_prepared"])["markets"]["US"]
    old_paths = {e["symbol"]: e["path"] for e in yaml.safe_load(Path(old["bridge"]).read_text())["sources"]}
    for entry in yaml.safe_load(Path(prepared["bridge"]).read_text())["sources"]:
        symbol = entry["symbol"]
        with Path(entry["path"]).open(newline="") as f, Path(old_paths[symbol]).open(newline="") as g:
            for current, previous in zip(csv.DictReader(f), csv.DictReader(g), strict=True):
                assert all(current[k] == v for k, v in previous.items())
                preserved += len(previous)
        native_input = pd.read_csv(entry["path"], index_col=0, parse_dates=True)
        for day in scores.index.intersection(native_input.index):
            if symbol not in scores:
                continue
            for field, values in [("score_weekly_rotation", scores), ("rotation_rsi3", rsi)]:
                a, b = native_input.at[day, field], values.at[day, symbol]
                assert (pd.isna(a) and pd.isna(b)) or np.isclose(a, b, rtol=1e-12, atol=1e-12)
                csv_values += 1
            assert bool(native_input.at[day, "rotation_market_allowed"]) == bool(gates.at[day])
    save(
        HERE / "independent_verification.json",
        dict(
            stock_decision_states=checks,
            known_stock_decision_states=known,
            scalar_momentum_and_source_rsi_checks=2 * checks,
            scalar_market_gate_checks=len(gates),
            native_csv_score_cells_checked=csv_values,
            inherited_string_cells_preserved=preserved,
            source_sha256=sha(HERE / "runtime/reference/Bensdorp.cs.txt"),
            no_account_return_or_fill_simulation=True,
            passed=True,
        ),
    )
    print("SCALAR_INPUT_CHECKS_PASSED", checks, "stock states", preserved, "old string cells", flush=True)


if __name__ == "__main__":
    main()
