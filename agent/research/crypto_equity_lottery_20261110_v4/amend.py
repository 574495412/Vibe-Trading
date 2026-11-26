"""Preserve failed pre-diagnostic input assertion and correct numeric tie handling."""

from datetime import datetime, timezone
from pathlib import Path
from common import HERE, read, save, sha

assert not (HERE / "protocol_v2.json").exists()
p = read(HERE / "protocol.json")
assert not (HERE / "runtime/inputs_v1/factor_tool_receipts.json").exists()
assert not list((HERE / "runtime/inputs_v1").glob("*/**/artifacts"))
failure = HERE / "runtime/input_failure_v1.log"
failure.write_bytes(Path("/tmp/vibe-lottery-prepare-v1.log").read_bytes())
p["supersedes_protocol_sha256"] = sha(HERE / "protocol.json")
p["technical_amendment"] = {
    "at_utc": datetime.now(timezone.utc).isoformat(),
    "factor_outcomes_seen": 0,
    "account_outcomes_seen": 0,
    "failed_preparation": str(failure),
    "failure_sha256": sha(failure),
    "changes": [
        "Compare same-origin normalized TRI; old source retained earlier TRI scale, OHLCV still exact.",
        "Round rank scores to12decimals before lexicographic tiebreak; fixes synthetic equal-rank sums affected by floating addition.",
        "New versioned inputdirectory, same financial rules,fees,windows,pools,signs,weights and threshold gates.",
    ],
}
for name in ["prepare.py", "run_native.py", "signal_engine.py"]:
    file = HERE / name
    digest = sha(file)
    p["source_hashes"][str(file)] = digest
    dest = HERE / "runtime/frozen_sources" / (digest + "_" + name)
    dest.write_bytes(file.read_bytes())
    p["source_snapshots"][str(file)] = str(dest)
for file, digest in p["source_hashes"].items():
    assert sha(file) == digest, file
save(HERE / "protocol_v2.json", p)
save(
    HERE / "active_freeze_receipt.json",
    {
        "protocol_sha256": sha(HERE / "protocol_v2.json"),
        "path": str(HERE / "protocol_v2.json"),
        "prior_protocol_sha256": sha(HERE / "protocol.json"),
        "factor_outcomes_seen": 0,
        "account_outcomes_seen": 0,
    },
)
print("TECHNICAL_AMENDMENT", sha(HERE / "protocol_v2.json"))
