"""Fix complete-position statistics independently of any new campaign outcomes."""

from datetime import datetime, timezone
from common import HERE, ROOT, read, save, sha

parent = HERE.parent / "crypto_equity_capital_20261110_v5"
assert not (HERE / "metric_protocol.json").exists()
for file, digest in read(parent / "completion.json")["evidence_hashes"].items():
    assert sha(file) == digest, file
p = read(parent / "protocol.json")
for file, digest in {**p["source_hashes"], **p["protected_hashes"]}.items():
    assert sha(file) == digest, file
files = [
    ROOT / f
    for f in [
        "agent/backtest/metrics.py",
        "agent/backtest/engines/base.py",
        "agent/src/skills/strategy-dev-manager/SKILL.md",
    ]
]
rows = []
for f in files:
    target = HERE / "runtime/prior_native_source" / (sha(f) + "_" + f.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(f.read_bytes())
    rows.append({"original": str(f), "snapshot": str(target), "sha256": sha(f)})
save(
    HERE / "metric_protocol.json",
    {
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "new_campaign_outcomes_seen": 0,
        "definition": "A campaign begins at an actual native open fill and ends at its actual close fill. All native realized TradeRecord slices sharing symbol/direction/first-entry clock belong to that campaign. Scale-in and partial exits never create new campaigns. Fees reconcile to all actual fills within a completed campaign.",
        "win": "Sum of native slice(pnl-allocatedcommission)>0 for the completed campaign;zero belongs to denominator. Includes terminal/liquidation closes,never winner-only natural closes. Price/tradingPnL excludes dividends/funding/financing,which remain in accountNAV and are disclosed separately.",
        "missing": "No fill evidence, ambiguous same-clock opens, unsupported position ownership, orphaned trades/fills, nonfinite amounts or unmatched fees => campaign metric unavailable; never infer flat from last partial exit.",
        "open": "Report open campaigns including ones without reductions. Open inventory never enters completed win denominator; historical qualification requires0open and0unclassified.",
        "backcompat": "Legacy win_rate and net_win_rate(slice) unchanged. New additive campaign metrics/artifact only;no execution behavior changes. Old reports/gates/failures preserved.",
        "scope": "Metricclarification is not permission to retrospectively declare older rejected candidates passed; report monthly criteria separately.",
        "parent_completion_sha256": sha(parent / "completion.json"),
        "source_preservation": rows,
    },
)
print("METRIC CONTRACT FROZEN")
