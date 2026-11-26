"""Verify event-side selection and the resulting net opportunities from saved panels."""

from math import fsum, isclose
from pathlib import Path

import numpy as np
import pandas as pd

from study import CANDIDATE, CONTROLS, HERE, MODELS, SIDES, read, receipt, write


def main():
    path = HERE / "result.json"
    result = read(path)
    selections = checks = 0
    for period, section in result["sections"].items():
        root = HERE / "diagnostics" / period
        prices = pd.read_csv(root / "gross/labels.csv.gz", index_col=0)
        funding = pd.read_csv(root / "funding.csv.gz", index_col=0)
        factors = {name: pd.read_csv(root / "gross" / name / "factor.csv.gz", index_col=0) for name in MODELS}
        for table in (funding, *factors.values()):
            assert table.index.equals(prices.index) and table.columns.equals(prices.columns)

        for side, sign in SIDES.items():
            observed = {name: [] for name in MODELS}
            dates = []
            for date, scores in factors[CANDIDATE].iterrows():
                event_picks = [coin for coin, score in scores.items() if score * sign > 0]
                if not event_picks:
                    continue
                picks = {CANDIDATE: event_picks}
                for name in CONTROLS:
                    available = factors[name].loc[date].dropna().to_dict()
                    picks[name] = sorted(available, key=lambda coin: -sign * available[coin])[:len(event_picks)]
                pairs = {name: [(prices.at[date, coin], funding.at[date, coin]) for coin in coins]
                         for name, coins in picks.items()}
                if not all(len(rows) == len(event_picks) and np.isfinite(rows).all() for rows in pairs.values()):
                    continue
                dates.append({"clock": pd.Timestamp(date).isoformat(), "selections": picks})
                for name, labels in pairs.items():
                    observed[name].extend(labels)
            assert dates == section["matched"][side]
            selections += len(dates)
            for bps, by_side in section["economics"].items():
                fee = int(bps) / 10_000
                for name, labels in observed.items():
                    expected = by_side[side][name]
                    if not labels:
                        assert expected is None
                        continue
                    values = [(sign * (price - cash) - fee - (1 + price) * fee) / (1 + fee)
                              for price, cash in labels]
                    count = len(values)
                    assert count == expected["labels"]
                    stats = {"mean": fsum(values) / count, "up_5pct": sum(x >= .05 for x in values) / count,
                             "down_5pct": sum(x <= -.05 for x in values) / count}
                    assert all(isclose(expected[key], value, abs_tol=1e-12, rel_tol=0) for key, value in stats.items())
                    checks += 1
    write(HERE / "verification.json", {"result": receipt(path), "verification_source": receipt(Path(__file__)),
                                      "matched_side_dates_reconciled": selections, "economics_rows_reconciled": checks})
    print(selections, checks, flush=True)


if __name__ == "__main__":
    main()
