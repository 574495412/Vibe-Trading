"""Extend the unchanged funding-volatility test backward to 2024."""

from collections import defaultdict
from pathlib import Path
import sys

import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from settlement_diagnostic import one_contract, summarize
from study import CANDIDATE, FACTORS, Registry, checked, load_window, native_review, read, receipt, tails, write


def main():
    registered = (
        HERE.parents[3] / "freqtrade/user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
        / "annual_2024/registrations"
    )
    verification = registered.parent / "input_verification.json"
    evidence = read(verification)
    assert evidence["decision_days"] == 366 and evidence["validated"]["native_files"] == 1488
    inputs = evidence["registered_native_plans"]["original"]
    plan = read(checked(inputs))
    root = HERE / "earlier_window"
    root.mkdir(exist_ok=False)
    primary_path = HERE / "result.json"
    primary = read(primary_path)
    assert not primary["advance"]
    frozen = read(HERE / "freeze.json")
    for path in frozen["sources"]:
        checked(path)
    write(root / "freeze.json", {
        "primary": receipt(primary_path), "implementation": receipt(Path(__file__)),
        "settlement_adapter": receipt(HERE / "settlement_diagnostic.py"),
        "validated_input": receipt(verification), "account_plan": inputs,
        "scope": "Unchanged source and factor gates. Retrospective 2024 corroboration after the primary screen.",
        "earlier_metrics_computed_before_freeze": False,
    })
    owner = Registry(zoo_root=HERE / "zoo")
    features, labels, future, raw_checks = load_window(plan)
    scores = {factor: owner.compute(factor, features) for factor in FACTORS}
    target = root / "labels.csv.gz"
    labels.to_csv(target, compression="gzip")
    native = {name: native_review(root / name, signals, target) for name, signals in scores.items()}
    diagnostic = tails(scores, labels, future)
    matched = pd.to_datetime(diagnostic["paired_clocks"], utc=True)
    selected, by_pair = {}, defaultdict(set)
    for factor, frame in scores.items():
        selected[factor] = [
            (clock, pair) for clock in matched for pair in frame.loc[clock].nlargest(4, keep="first").index
        ]
        for clock, pair in selected[factor]:
            by_pair[pair].add(clock)
    hashes = read(checked(plan["data_receipts"]))
    realized = {pair: one_contract(plan, hashes, pair, clocks) for pair, clocks in by_pair.items()}
    amounts = {name: [(labels.at[clock, pair], realized[pair][clock])
                      for clock, pair in picks if clock in realized[pair]]
               for name, picks in selected.items()}
    write(root / "result.json", {
        "predictive": native, "tails": diagnostic, "with_mark_based_funding": summarize(amounts),
        "input_quality": raw_checks, "known_primary_result": receipt(primary_path),
        "pooled_2024_2026_promotion": False, "new_native_accounts": 0, "orders_enabled": False,
    })
    print("2024", len(matched), native[CANDIDATE]["ic_mean"], "paired clocks with same rules", flush=True)


if __name__ == "__main__":
    main()
