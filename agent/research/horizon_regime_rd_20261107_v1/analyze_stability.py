"""Describe offset and observed-state stability from native diagnostic receipts."""

import argparse

import pandas as pd

from common import HERE, read, save


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepared", default="main_v1")
    args = parser.parse_args()
    folder = HERE / "runtime" / args.prepared
    protocol = read(folder / "protocol.json")
    rows = read(folder / "factor_receipts.json")
    lookup = {(r["market"], r["horizon"], r["split"], r["offset"], r["factor"]): r for r in rows}
    comparisons = []
    for market in protocol["markets"]:
        for horizon in protocol["horizons"]:
            for split in ("all", "trend", "range", "risk"):
                for factor in protocol["factor_ids"]:
                    a = lookup[market, horizon, split, 0, factor]
                    b = lookup[market, horizon, split, horizon // 2, factor]
                    comparisons.append({
                        "market": market, "horizon": horizon, "split": split, "factor": factor,
                        "n_primary": a["result"].get("ic_count", 0), "n_alternate": b["result"].get("ic_count", 0),
                        "ic_primary": a["result"].get("ic_mean"), "ic_alternate": b["result"].get("ic_mean"),
                        "ir_primary": a["result"].get("ir"), "ir_alternate": b["result"].get("ir"),
                        "both_offsets_gate": a["descriptive_gate"] and b["descriptive_gate"],
                        "insufficient_either_offset": min(a["result"].get("ic_count", 0), b["result"].get("ic_count", 0)) < 12,
                    })
    frame = pd.DataFrame(comparisons)
    frame.to_csv(HERE / "stage_horizon_stability.csv", index=False)
    passed = frame.loc[frame.both_offsets_gate]
    save(HERE / "stability.json", {
        "factor_horizon_state_checks": len(frame),
        "both_offsets_descriptive_gate": passed.to_dict("records"),
        "insufficient_either_offset": int(frame.insufficient_either_offset.sum()),
        "not_used_to_reselect_account_rules": True,
        "multiple_testing_adjusted": False,
        "independent_oos": False,
        "interpretation": "Two overlapping offset designs are sensitivity checks, not independent replications or strategy qualification.",
    })
    print(passed.to_string(index=False))


if __name__ == "__main__":
    main()
