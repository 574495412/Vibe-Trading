"""Preserve partial US diagnostics and use already-owned HK exceptional closures."""

from datetime import datetime, timezone
from pathlib import Path
from common import HERE, read, save, sha

assert not (HERE / "protocol_v3.json").exists()
p = read(HERE / "protocol_v2.json")
failure = HERE / "runtime/input_failure_v2.log"
failure.write_bytes(Path("/tmp/vibe-lottery-prepare-v2.log").read_bytes())
partial = list((HERE / "runtime/inputs_v2").glob("US/*/diagnostics/*/artifacts/factor/*/ic_summary.json"))
assert len(partial) == 20
p["supersedes_protocol_sha256"] = sha(HERE / "protocol_v2.json")
p["previous_amendment"] = p.pop("technical_amendment")
p["technical_amendment"] = {
    "at_utc": datetime.now(timezone.utc).isoformat(),
    "account_outcomes_seen": 0,
    "partial_factor_artifacts_generated": 20,
    "factor_values_viewed": 0,
    "partial_factor_hashes": {str(f): sha(f) for f in partial},
    "failed_preparation": str(failure),
    "failure_sha256": sha(failure),
    "changes": "Venuecalendar validation includes inherited exceptional full-day HK closures 2023-07-17/09-01/09-08. No inputbar changes, imputedbars or financial-rule changes.",
    "official_evidence": {
        d: "https://www.hkex.com.hk/News/Market-Communications/2023/" + key + "?sc_lang=en"
        for d, key in [("2023-07-17", "2307172news"), ("2023-09-01", "2309012news"), ("2023-09-08", "2309083news")]
    },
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
save(HERE / "protocol_v3.json", p)
save(
    HERE / "active_freeze_receipt.json",
    {
        "path": str(HERE / "protocol_v3.json"),
        "protocol_sha256": sha(HERE / "protocol_v3.json"),
        "partial_factor_artifacts_generated": 20,
        "factor_values_viewed": 0,
        "account_outcomes_seen": 0,
        "economic_parameters_unchanged": True,
    },
)
print("CALENDAR_AMENDMENT", sha(HERE / "protocol_v3.json"))
