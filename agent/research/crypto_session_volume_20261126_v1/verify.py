"""Independently reconcile the large-move statistics from native diagnostic panels."""

from pathlib import Path

import numpy as np
import pandas as pd

from study import HERE, MODELS, read, receipt, write


def main():
    path = HERE / "result.json"
    result = read(path)
    checks = 0
    for period, outcome in result["sections"].items():
        diagnostics = HERE / "diagnostics" / period
        gross = pd.read_csv(diagnostics / "gross/labels.csv.gz", index_col=0)
        funding = pd.read_csv(diagnostics / "funding_to_open.csv.gz", index_col=0)
        assert funding.index.equals(gross.index) and funding.columns.equals(gross.columns)
        matched = np.ones(len(gross), dtype=bool)
        selected = {}
        for name in MODELS:
            scores = pd.read_csv(diagnostics / "gross" / name / "factor.csv.gz", index_col=0)
            assert scores.index.equals(gross.index) and scores.columns.equals(gross.columns)
            for side, sign in (("long", 1), ("short", -1)):
                indices = np.argsort(-sign * scores.to_numpy(), axis=1, kind="stable")[:, :8]
                prices = np.take_along_axis(gross.to_numpy(), indices, axis=1)
                cash = np.take_along_axis(funding.to_numpy(), indices, axis=1)
                matched &= (np.isfinite(prices) & np.isfinite(cash)).all(axis=1)
                selected[name, side] = sign, prices, cash
        assert list(pd.DatetimeIndex(gross.index[matched]).map(pd.Timestamp.isoformat)) == outcome["matched_economic_dates"]
        for bps, models in outcome["by_cost_bp"].items():
            fee = int(bps) / 10_000
            for (name, side), (sign, prices, cash) in selected.items():
                prices = prices[matched]
                net = (sign * (prices - cash[matched]) - fee * (2 + prices)) / (1 + fee)
                expected = models[name][side]
                assert net.size == expected["labels"]
                independently_computed = (net.mean(), (net >= 0.05).mean(), (net <= -0.05).mean())
                native = tuple(expected[key] for key in ("mean", "up_5pct", "down_5pct"))
                np.testing.assert_allclose(independently_computed, native, atol=1e-12, rtol=0)
                checks += 1
    write(HERE / "verification.json", {"result": receipt(path), "source": receipt(Path(__file__)),
                                      "reconciled_economic_rows": checks, "all_matched_clocks_exact": True})
    print(checks)


if __name__ == "__main__":
    main()
