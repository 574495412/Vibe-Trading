"""Complete frozen sources -> two admitted tone inputs, never external NAV."""
from collections import Counter, defaultdict
from decimal import Decimal
import importlib.util
import json
from pathlib import Path

import pandas as pd

from backtest.loaders.earnings_tone_change import admit_tone_change_inputs
from src.quantlib.frozen_finbert import file_sha

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def require_complete_inputs():
    validation = read(HERE / "validation_protocol.json")
    parent = Path(validation["parent_text_study"])
    spec = importlib.util.spec_from_file_location("frozen_tone_level_input_gate", parent / "build_inputs.py")
    owner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(owner)
    manifest = owner.require_complete_inputs()
    terminal = parent / "runtime/pipeline_terminal.json"
    if not terminal.exists() or read(terminal)["status"] != "finished_native_study_pending_review":
        raise RuntimeError("Parent frozen native pipeline must finish before separate innovation accounts")
    receipt = parent / "runtime/inputs/receipt.json"
    if not receipt.exists() or read(receipt)["status"] != "complete":
        raise RuntimeError("Parent full native text-admission receipt required")
    return manifest


def main():
    manifest = require_complete_inputs()
    validation = read(HERE / "validation_protocol.json")
    parent = Path(validation["parent_text_study"])
    probe = Path(validation["source_predecessor_probe"])
    dependencies = dict(validation["source_dependencies"])
    dependencies.update(read(probe / "results.json")["dependencies"])
    parent_receipt = parent / "runtime/inputs/receipt.json"
    dependencies.update(read(parent_receipt)["dependencies"])
    dependencies[str(parent_receipt)] = file_sha(parent_receipt)
    for path, digest in dependencies.items():
        if file_sha(Path(path)) != digest:
            raise ValueError("Frozen source dependency changed: " + path)
    pairs = {r["current"]["key"]: r for r in read(probe / "runtime/predecessor_pairs.json")}
    originals = read(validation["event_manifest"])
    by_key = defaultdict(list)
    selected = {}
    for symbol, rows in originals.items():
        for row in rows:
            key = row["issuer_cik"].zfill(10) + "__" + row["accession"]
            by_key[(key, symbol)].append(row)
            if (symbol, row["decision"]) in selected:
                raise ValueError("Duplicate original decision mapping")
            selected[(symbol, row["decision"])] = row
    inferences = {e["key"]: read(parent / "runtime/sentiment" / (e["key"] + ".json"))
                  for e in manifest["events"]}
    parent_market = read(validation["parent_prepared"])["markets"]["US"]
    decisions = parent_market["calendars"]["monthly"]["decisions"]
    symbols = pd.read_csv(validation["price_label_path"], nrows=0, index_col=0).columns.tolist()
    clocks = read(validation["decision_clocks"])
    rows, reasons, checks = [], Counter(), 0
    for day in decisions:
        for symbol in symbols:
            current = selected.get((symbol, day))
            admitted = dict(current_tone=None, previous_tone=None, reason="no_original_selected_event",
                            quarterly_identity_certified=False, historical_first_seen_certified=False)
            if current:
                key = current["issuer_cik"].zfill(10) + "__" + current["accession"]
                pairing = pairs[key]
                previous = previous_inference = None
                if pairing["status"] == "paired":
                    previous_key = current["issuer_cik"].zfill(10) + "__" + pairing["predecessor"]["accession"]
                    eligible = [r for r in by_key[(previous_key, symbol)] if r["decision"] <= day]
                    if eligible:
                        previous = max(eligible, key=lambda r: r["decision"])
                        previous_inference = inferences[previous_key]
                admitted = admit_tone_change_inputs(current, inferences[key], previous, previous_inference,
                    pairing, symbol=symbol, decision_at=clocks[day]["asof"])
                if admitted["reason"] is None:
                    # Independent Decimal probability arithmetic, not Registry's
                    # subtraction or a second account calculation.
                    for name, inference in [("current_tone", inferences[key]), ("previous_tone", previous_inference)]:
                        probabilities = inference["inference"]["sentence_probabilities"]
                        direct = sum(Decimal.from_float(p[0])-Decimal.from_float(p[1]) for p in probabilities)/Decimal(len(probabilities))
                        assert abs(float(direct)-admitted[name]) < 1e-12
                        checks += 1
            rows.append(dict(symbol=symbol, decision=day, **admitted))
            if admitted["reason"]:
                reasons[admitted["reason"]] += 1
    assert len(rows) == 20790 and len(decisions) == 42 and len(symbols) == 495
    out = HERE / "runtime/inputs"
    out.mkdir(exist_ok=False)
    (out / "snapshots.json").write_text(json.dumps(rows, indent=2, allow_nan=False) + "\n")
    dependencies[str(parent / "runtime/pipeline_terminal.json")] = file_sha(parent / "runtime/pipeline_terminal.json")
    project = HERE.parents[2]
    for path in [HERE / "validation_protocol.json", *HERE.glob("*.py"), *[project / n for n in (
        "agent/backtest/loaders/earnings_tone_change.py", "agent/backtest/loaders/sec_earnings_sequence.py",
        "agent/backtest/loaders/earnings_text_panel.py", "agent/src/factors/zoo/core/earnings_tone_change.py")]]:
        dependencies[str(path)] = file_sha(path)
    receipt = dict(status="complete", snapshots=len(rows), symbols=len(symbols), decisions=len(decisions),
                   finite=sum(r["current_tone"] is not None for r in rows), reasons=dict(reasons),
                   independent_probability_input_checks=checks, dependencies=dependencies,
                   native_factor_analysis_calls=0, native_accounts=0,
                   quarterly_identity_certified=False, historical_first_seen_certified=False)
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    print(json.dumps({k: v for k, v in receipt.items() if k != "dependencies"}), flush=True)


if __name__ == "__main__":
    main()
