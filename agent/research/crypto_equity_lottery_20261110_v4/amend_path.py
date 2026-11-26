"""Correct a parent preparation-path typo; no outcomes or financial changes."""

from datetime import datetime, timezone
from pathlib import Path
from common import HERE, V2, read, save, sha

assert not (HERE / "protocol_v4.json").exists()
assert (V2 / "runtime/inputs_v2/prepared.json").exists()
assert not list((HERE / "runtime/inputs_v3").glob("*/**/ic_summary.json"))
p = read(HERE / "protocol_v3.json")
p["prior_calendar_amendment"] = p.pop("technical_amendment")
failure = HERE / "runtime/input_failure_v3.log"
failure.write_bytes(Path("/tmp/vibe-lottery-prepare-v3.log").read_bytes())
p["supersedes_protocol_sha256"] = sha(HERE / "protocol_v3.json")
p["technical_amendment"] = {
    "at_utc": datetime.now(timezone.utc).isoformat(),
    "account_outcomes_seen": 0,
    "new_factor_artifacts": 0,
    "failure_sha256": sha(failure),
    "change": "Correct parent V2 prepared path accidentally changed by directory-version replacement; no financial rule/data-value changes.",
}
for name in ["prepare.py", "run_native.py"]:
    file = HERE / name
    digest = sha(file)
    p["source_hashes"][str(file)] = digest
    dest = HERE / "runtime/frozen_sources" / (digest + "_" + name)
    dest.write_bytes(file.read_bytes())
    p["source_snapshots"][str(file)] = str(dest)
for file, digest in p["source_hashes"].items():
    assert sha(file) == digest, file
save(HERE / "protocol_v4.json", p)
save(
    HERE / "active_freeze_receipt.json",
    {
        "path": str(HERE / "protocol_v4.json"),
        "protocol_sha256": sha(HERE / "protocol_v4.json"),
        "partial_factor_artifacts_generated": 20,
        "factor_values_viewed": 0,
        "account_outcomes_seen": 0,
        "economic_parameters_unchanged": True,
    },
)
print("PATH_AMENDMENT", sha(HERE / "protocol_v4.json"))
