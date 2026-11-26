"""Freeze the completed input rejection, including source-byte references."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    result = json.loads((HERE / "results.json").read_text())
    assert result["native_attempts"] == result["actual_initial_bench_rows"] == 0
    assert result["maximum_possible_supported_text_states"] < result["required_known_states"]
    manifest = HERE / "evidence_manifest.json"
    assert not manifest.exists(), "Preserve sealed evidence"
    files = {p for p in HERE.iterdir() if p.is_file() and p != manifest}
    for name in ["archive_receipts.json", "article_receipts.json"]:
        for receipt in json.loads((HERE / name).read_text()):
            path = Path(receipt["path"])
            assert sha(path) == receipt["captured_bytes_sha256"]
            files.add(path)
    manifest.write_text(json.dumps(dict(
        type="input_readiness_rejection_not_financial_backtest",
        source_files_and_research_files={str(p): sha(p) for p in sorted(files)},
        original_financial_inputs=json.loads(Path(json.loads((HERE / "protocol.json").read_text())["parent_prepared"]).read_text())["markets"]["US"]["input_hashes"],
        previous_studies_unchanged=True,
        native_accounts=0, actual_initial_benches=0, goal_complete=False), indent=2) + "\n")
    print("SEALED_INPUT_REJECTION", len(files), "files")


if __name__ == "__main__":
    main()
