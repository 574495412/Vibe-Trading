"""Decompose the matched long's label into price, funding and both fills."""

from math import fsum, isclose
from pathlib import Path

import pandas as pd

from study import HERE, read, receipt, write


def main():
    result = receipt(HERE / "result.json")
    sections = read(result["path"])["sections"]
    output = {}
    for year, section in sections.items():
        root = HERE / "diagnostics" / year
        markets = pd.read_csv(root / "gross/labels.csv.gz", index_col=0)
        funding = pd.read_csv(root / "funding.csv.gz", index_col=0)
        assert markets.index.equals(funding.index) and markets.columns.equals(funding.columns)
        clocks = {pd.Timestamp(clock).isoformat(): clock for clock in markets.index}
        groups = {}
        for name, summary in section["economics"]["15"]["long"].items():
            if summary is None:
                continue
            keys = [(clocks[row["clock"]], coin) for row in section["matched"]["long"]
                    for coin in row["selections"][name]]
            gross = fsum(markets.at[clock, coin] for clock, coin in keys) / len(keys)
            received = -fsum(funding.at[clock, coin] for clock, coin in keys) / len(keys)
            fee = 15 / 10_000
            costs = -fee * (2 + gross)
            parts = {key: value / (1 + fee) for key, value in (
                ("trade_price", gross), ("funding_received", received), ("costs", costs),
            )}
            assert len(keys) == summary["labels"]
            assert isclose(fsum(parts.values()), summary["mean"], abs_tol=1e-12, rel_tol=0)
            groups[name] = {"opportunities": len(keys), "mean_components": parts}
        output[year] = groups
    write(HERE / "pnl_attribution.json", {"result": result, "source": receipt(Path(__file__)),
                                        "cost_bps_per_side": 15, "long_label_contributions": output})


if __name__ == "__main__":
    main()
