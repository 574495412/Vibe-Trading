"""Frozen publisher-panel diagnostic input; no account or alpha selection."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json

HERE = Path(__file__).resolve().parent
STUDIES = HERE.parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def freeze(path, value):
    text = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    path = Path(path)
    if path.exists():
        assert path.read_text() == text, f"Frozen input differs: {path}"
    else:
        path.write_text(text)


def main():
    prior = STUDIES / "us_pre2021_complex_return_inputs_20261111_v1"
    source_plan = read(prior / "full_release_inventory_plan.json")
    availability = read(prior / "full_release_availability.json")
    members = read(source_plan["member_file"])["rows"]
    publisher = STUDIES / "broad_security_lifecycle_20261105_v1/github_source/bridge_membership.py.txt"
    literals = {}
    # Parse literal data only. Never execute publisher Python.
    for node in ast.parse(publisher.read_text()).body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in ("KNOWN_RENAMES", "RELABEL"):
                    literals[target.id] = ast.literal_eval(node.value)
    missing = set(availability["exact_labels_missing"])
    mapping = {}
    for member in members:
        symbol = member["symbol"]
        if symbol not in missing:
            label, kind = symbol, "exact_publisher_label"
        elif symbol in literals["KNOWN_RENAMES"]:
            label, kind = literals["KNOWN_RENAMES"][symbol], "publisher_rename_lead"
        elif symbol in ("BF.B", "BRK.B"):
            label, kind = symbol.replace(".", "-"), "class_punctuation_lead"
        elif symbol == "INFO":
            record = literals["RELABEL"][symbol]
            assert record == [("INFO-202203", "1900-01-01", "2022-03-01")]
            label, kind = record[0][0], "publisher_recycled_ticker_epoch_lead"
        else:
            raise ValueError(symbol)
        mapping[symbol] = dict(label=label, mapping_kind=kind,
            anchor_cik=member["raw_source_cik"], legal_identity_admitted=False)
    assert len(mapping) == len(set(r["label"] for r in mapping.values())) == 505
    protocol = dict(purpose="Audit full publisher reference for fixed2020 cohort before factor/account evaluation",
        source=source_plan["file"], source_sha256=source_plan["sha256"],
        members=source_plan["member_file"], members_sha256=sha(source_plan["member_file"]),
        publisher_mapping_source=str(publisher), publisher_mapping_sha256=sha(publisher),
        mapping=mapping, interval=["2019-01-01", "2022-12-31"],
        policy="No imputation, price rescaling, inferred cash or fuzzy ticker matching; all505 original columns retained",
        identity_policy="Publisher aliases remain leads until primary issuer/class and price-path checks. Same label is not identity proof.",
        history_policy="No automatic admission of APA or MYL/VTRS predecessor momentum; explicit security-epoch decision remains required",
        terminal_policy="Publisher continuation beyond merger is not continued original-member selection eligibility",
        diagnostics="Availability, explicit row sources, missingness, adjustment events and raw-source growth comparison only",
        native_workflow="After input admission: Registry/factor_analysis; hypothesis/config/SignalEngine/native backtest/actual bench readback",
        source_vintage_certified=False, factor_returns_computed=False, strategy_returns_computed=False,
        previous_outcomes_seen=True, independent_oos=False, production_eligible=False, orders_enabled=False)
    freeze(HERE / "protocol.json", protocol)
    print("FROZEN505 mappings;23 explicit source leads; no identity or factor admission")


if __name__ == "__main__":
    main()
