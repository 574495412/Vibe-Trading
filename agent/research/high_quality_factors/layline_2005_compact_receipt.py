"""Make a compact audit receipt while binding the retained full conflict record."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def compact(full_path: Path, output: Path) -> None:
    raw = full_path.read_bytes()
    full = json.loads(raw)
    conflicts = full.pop("duplicate_metadata_conflicts")
    if len(conflicts) != full["source_counts"]["duplicate_metadata_conflict_groups"]:
        raise ValueError("full conflict count does not reconcile")
    full["full_receipt"] = {
        "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
        "location": "data/layline_insider_v430/primary_full_receipt.json",
        "conflict_groups": len(conflicts), "first_three_conflicts": conflicts[:3],
        "note": "Full receipt is retained locally in ignored data; its complete bytes can be regenerated from the fixed ZIP using layline_2005_issuer_audit.py.",
    }
    output.write_text(json.dumps(full, indent=2, ensure_ascii=True, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("full", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    compact(args.full, args.output)
