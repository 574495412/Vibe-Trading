"""Independent source/segment checks, with no portfolio or factor calculation."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import yaml

from common import HERE, ROOT, QUOTE, read, save, sha


def main():
    book = read(HERE / "event_book.json")
    assert book["reviewed_member_events"] == len(book["events"]) == 22
    assert len({r["source_sha256"] for r in book["events"]}) == 21
    for event in book["events"]:
        assert sha(event["source_file"]) == event["source_sha256"]
    assert book["child_identity_correction"]["wrong_security_used_in_accounts"] is False
    assert book["child_identity_correction"]["corrected_symbol"] == "MBC"
    aliases = read(HERE / "runtime/parent_aliases_v1/receipts.json")
    assert len(aliases) == 3
    total = 0
    for row in aliases:
        target = pd.read_csv(row["path"], index_col=0, parse_dates=True, float_precision="round_trip")
        assert sha(row["path"]) == row["sha256"] and len(target) == 1008
        assert sha(row["rule"]["notice_file"]) == row["rule"]["notice_sha256"]
        segments = []
        for segment in row["segments"]:
            assert sha(segment["source_path"]) == segment["source_sha256"]
            frame = pd.read_csv(segment["source_path"], index_col=0, parse_dates=True, float_precision="round_trip")
            frame = frame.loc[(frame.index >= segment["valid_from"]) & (frame.index < segment["valid_to"])]
            assert len(frame) == segment["selected_rows"]
            segments.append(frame)
        original = pd.concat(segments).sort_index()
        assert original.index.equals(target.index)
        np.testing.assert_allclose(original.to_numpy(), target.to_numpy(), rtol=0, atol=1e-12)
        total += row["additional_observed_sessions"]
    assert total == 682
    cohort = read(HERE / "cohort_extension.json")
    source = yaml.safe_load(Path(cohort["bridge_path"]).read_text())["sources"]
    old = yaml.safe_load(Path(read(QUOTE / "cohort_candidate_review.json")["bridge_path"]).read_text())["sources"]
    assert {r["symbol"] for r in source} == {r["symbol"] for r in old}
    assert len(source) == 505
    assert "MBI" not in {r["provider_symbol"] for r in cohort["source_roles"]}
    exceptions = cohort["remaining_quote_exceptions"]
    assert len(exceptions) == 44
    counts = {name:sum(bool(r[name]) for r in exceptions) for name in ("prefix", "tail", "interior")}
    assert counts == dict(prefix=24, tail=19, interior=1)
    assert sum(len(r["interior"]) for r in exceptions) == 4
    assert len(cohort["existing_core_successor_names"]) == len(cohort["additional_execution_only_names"]) == 6
    frozen = read(HERE / "frozen_window_candidates.json")
    assert sha(frozen["source_path"]) == frozen["source_sha256"]
    assert frozen["available_frozen_candidates"] == 13
    before = HERE.parent / "us_one_to_one_successor_native_20261111_v1/runtime/owners_before"
    archive = {str(ROOT / p): str(before / (p.replace("/", "__") + ".txt")) for p in (
        "agent/backtest/engines/us_cash_account.py", "agent/src/skills/strategy-dev-manager/SKILL.md")}
    owner_resolution = []
    for path, digest in read(HERE / "protocol.json")["owner_sha256"].items():
        actual = path if sha(path) == digest else archive[path]
        assert sha(actual) == digest
        owner_resolution.append(dict(source=path, resolved_file=actual, sha256=digest))
    save(HERE / "verification.json", dict(reviewed_events=22, unique_primary_completion_filings=21,
        same_share_aliases=3, exact_selected_source_values_preserved=True, additional_observed_dates=682,
        original_selection_members_preserved=505, candidate_rows=cohort["candidate_rows"],
        complete_structural_windows=461, remaining_exception_counts=counts,
        wrong_MBI_excluded=True, early_window_frozen_candidates=13, protocol_owner_resolution=owner_resolution,
        independent_account_returns_computed=False, this_directory_native_accounts=0,
        full_strategy_universe_ready=False, production_eligible=False))
    print("AUDITED_TERMINAL_SOURCES 22 events, 3 exact aliases, 505 original members, 44 exceptions retained")


if __name__ == "__main__":
    main()
