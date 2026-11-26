"""Reuse sealed source inputs; stage native quote extras without new market data."""
from copy import deepcopy
import csv
from pathlib import Path

import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha


def main():
    protocol = read(HERE / "protocol.json")
    for path, digest in protocol["inputs"].items():
        assert sha(path) == digest, path
    source = HERE.parent / "bensdorp_mrl_inputs_native_20261113_v1"
    seal = read(source / "evidence_manifest.json")
    for path, digest in seal["files"].items():
        assert sha(path) == digest, path
    original = read(protocol["parent_prepared"])
    item = deepcopy(original["markets"]["US"])
    for path, digest in item["input_hashes"].items():
        assert sha(path) == digest, path
    panels = {field: pd.read_parquet(source / "runtime/inputs" / (key + ".parquet"))
              for field, key in dict(mrl_candidate="entry", mrl_rsi3="source_rsi3", mrl_limit="entry_limit",
                                    mrl_stop="initial_stop", mrl_target="profit_target").items()}
    out = HERE / "runtime/inputs_recent"
    out.mkdir(parents=True, exist_ok=False)
    bridge = yaml.safe_load(Path(item["bridge"]).read_text())
    entries, quote_cells = [], 0
    for old in bridge["sources"]:
        entry = deepcopy(old); symbol = old["symbol"]
        path = out / (symbol + ".csv")
        with open(old["path"], newline="") as origin, path.open("w", newline="") as target:
            reader = csv.DictReader(origin)
            writer = csv.DictWriter(target, fieldnames=reader.fieldnames + list(panels))
            writer.writeheader()
            for row in reader:
                day = pd.Timestamp(row[reader.fieldnames[0]])
                row.update({field: "" for field in panels})
                if symbol in panels["mrl_candidate"] and day in panels["mrl_candidate"].index:
                    for field, panel in panels.items():
                        value = panel.at[day, symbol]
                        if pd.notna(value): row[field] = repr(float(value))
                writer.writerow(row)
        with open(old["path"], newline="") as a, path.open(newline="") as b:
            for before, after in zip(csv.DictReader(a), csv.DictReader(b), strict=True):
                assert all(after[k] == value for k, value in before.items())
                quote_cells += len(before)
        entry["path"] = str(path)
        entry["columns"].update({field: field for field in panels})
        entries.append(entry)
    target = out / "data_bridge.yaml"; target.write_text(yaml.safe_dump(dict(sources=entries), sort_keys=False))
    base = out / "base_config.json"; base.write_bytes(Path(item["base_config"]).read_bytes())
    budget = pd.read_csv(item["budget_path"], float_precision="round_trip")
    budget["baseline"] = budget.adaptive; budget["full_control"] = 1.; budget["mrl_source"] = 1.
    budget.to_csv(out / "budget_schedule.csv", index=False)
    dates = panels["mrl_candidate"].index
    decision = dates[(dates >= "2023-03-31") & (dates < "2026-09-30")]
    execution = dates[(dates >= "2023-04-03") & (dates <= "2026-09-30")]
    assert len(decision) == len(execution) == 877
    item["calendars"]["daily"] = dict(decisions=list(decision.strftime("%Y-%m-%d")), executions=list(execution.strftime("%Y-%m-%d")))
    item.update(bridge=str(target), bridge_sha256=sha(target), base_config=str(base), base_config_sha256=sha(base),
                budget_path=str(out / "budget_schedule.csv"), budget_sha256=sha(out / "budget_schedule.csv"),
                input_hashes={s["path"]: sha(s["path"]) for s in entries}, score_policy="baseline")
    save(out / "factor_receipts.json", [])
    (out / "protocol.json").write_bytes((HERE / "protocol.json").read_bytes())
    dependencies = dict(protocol["inputs"])
    dependencies.update({str(p): sha(p) for p in list(HERE.glob("*.py")) + [out / "budget_schedule.csv"]})
    save(out / "prepared.json", dict(cohort="recent", protocol_sha256=sha(HERE / "protocol.json"),
                                    source_and_input_hashes=dependencies, markets={"US": item}))
    save(HERE / "input_verification.json", dict(quote_and_old_feature_text_cells_preserved=quote_cells,
         original_cohort=495, native_quote_sources=len(entries), daily_decisions=877,
         native_factor_analysis_calls=0, new_registry_factors=0, original_source_inputs_seal_verified=True,
         source_candidate_stockdays=1646, new_market_or_dividend_action_requests=0))
    print("PREPARED_NATIVE_MRL", quote_cells, "old CSV cells preserved;877 source decisions", flush=True)


if __name__ == "__main__":
    main()
