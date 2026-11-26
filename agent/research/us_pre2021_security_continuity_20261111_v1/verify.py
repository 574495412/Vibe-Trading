"""Read-only independent source-count and sealed-object checks (no accounts)."""
import csv
from pathlib import Path

from capture_sources import HERE, read, sha


def main():
    completion = read(HERE / "completion.json")
    for name, digest in completion["sha256"].items():
        assert sha(HERE / name) == digest, name
    for name, digest in completion["external_references_sha256"].items():
        assert sha(name) == digest, name
    review = read(HERE / "cohort_review.json")
    profiles = read(review["profiles_path"])
    expected = set(read(Path(review["bridge_path"]).parent / "plan.json")["expected_sessions"])
    rows, invalid, complete = 0, 0, 0
    for profile in profiles:
        with open(profile["path"], newline="") as file:
            source = list(csv.DictReader(file))
        dates = [r["date"] for r in source]
        assert dates == sorted(set(dates))
        assert set(dates).issubset(expected)
        bad = []
        for row in source:
            o, h, l, c = (float(row[k]) for k in ("open", "high", "low", "close"))
            if min(o, h, l, c) <= 0 or h < max(o, l, c) or l > min(o, h, c):
                bad.append(row["date"])
        assert bad == profile["invalid_ohlc_dates"]
        assert len(source) == profile["rows"]
        assert len(expected.difference(dates)) == profile["missing_sessions"]
        rows += len(source)
        invalid += len(bad)
        complete += int(set(dates) == expected and not bad)
    assert rows == review["source_rows"] == 494118
    assert invalid == review["invalid_ohlc_rows"] == 17
    assert complete == review["complete_structural_quote_windows"] == 451
    assert rows - invalid == review["native_local_loader_rows"] == 494101
    old = read(HERE / "composed_alias_review.json")
    latest = read(HERE / "composed_alias_review_v2.json")
    for before, after in zip(old["relations"], latest["relations"]):
        assert before["canonical_symbol"] == after["canonical_symbol"]
        assert Path(before["path"]).read_bytes() == Path(after["path"]).read_bytes()
        with open(after["path"], newline="") as file:
            restored = list(csv.DictReader(file))
        original = []
        for segment in after["segments"]:
            assert sha(segment["source_path"]) == segment["source_sha256"]
            with open(segment["source_path"], newline="") as file:
                original += [r for r in csv.DictReader(file)
                             if segment["valid_from"] <= r["date"] < segment["valid_to"]]
        assert original == restored and len(restored) == 1008
    assert len(latest["relations"]) == 5
    assert completion["new_native_accounts"] == completion["actual_new_benches"] == 0
    assert not completion["full_strategy_universe_ready"] and not completion["production_eligible"]
    print("VERIFIED_CONTINUITY_INPUTS", len(profiles), "symbols", rows, "source rows", invalid, "invalid retained", flush=True)


if __name__ == "__main__":
    main()
