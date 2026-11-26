"""Independently reconstruct the short selections and endpoint net results."""

from math import fsum, isclose
from pathlib import Path

import numpy as np
import pandas as pd

from study import BTC, CANDIDATE, HERE, MODELS, REFERENCE, read, receipt, write


def main():
    path = HERE / "result.json"
    recorded = read(path)
    checks = clocks = 0
    for scope, report in recorded["sections"].items():
        root = HERE / "diagnostics" / scope
        gross = pd.read_csv(root / "gross/labels.csv.gz", index_col=0)
        funding = pd.read_csv(root / "funding.csv.gz", index_col=0)
        tables = {name: pd.read_csv(root / "gross" / name / "factor.csv.gz", index_col=0,
                                   float_precision="round_trip") for name in MODELS}
        assert all(t.index.equals(gross.index) and t.columns.equals(gross.columns) for t in (funding, *tables.values()))
        groups = {name: [] for name in (*MODELS, REFERENCE)}
        sessions = []
        for day in gross.index:
            matched = {}
            for name, table in tables.items():
                values = table.loc[day].dropna().to_dict()
                matched[name] = sorted(values, key=values.__getitem__)[:8]
            assert all(tables[CANDIDATE].at[day, coin] < 0 for coin in matched[CANDIDATE])
            matched[REFERENCE] = [BTC]
            observed = {name: [(gross.at[day, coin], funding.at[day, coin]) for coin in coins]
                        for name, coins in matched.items()}
            if not all(np.isfinite(rows).all() for rows in observed.values()):
                continue
            sessions.append({"clock": pd.Timestamp(day).isoformat(), "symbols": matched})
            for name, rows in observed.items():
                groups[name].extend(rows)
        assert sessions == report["matched"]
        clocks += len(sessions)
        for bps, values in report["economics"].items():
            fee = int(bps) / 10_000
            for name, series in groups.items():
                if not series:
                    assert values[name] is None
                    continue
                net = [(cash + 1 - (1 + price) - fee - fee * (1 + price)) / (1 + fee) for price, cash in series]
                n = len(net)
                observed = {"mean": fsum(net) / n, "up_5pct": sum(x >= .05 for x in net) / n,
                            "down_5pct": sum(x <= -.05 for x in net) / n}
                assert n == values[name]["labels"]
                assert all(isclose(number, values[name][k], abs_tol=1e-12, rel_tol=0) for k, number in observed.items())
                checks += 1
    write(HERE / "verification.json", {"result": receipt(path), "source": receipt(Path(__file__)),
                                      "reconciled_decision_dates_across_sections": clocks, "economic_rows": checks})
    print(clocks, checks, flush=True)


if __name__ == "__main__":
    main()
