"""Reassess the original capital-transfer pair under the pre-frozen trade metric.

No new signals or financial parameters: original controls versus existing gains.
Previous monthly-criterion rejections remain untouched.
"""

from datetime import datetime, timezone
from pathlib import Path
import os
import yaml
from common import HERE, ROOT, read, save, sha

assert not (HERE / "reassessment_protocol.json").exists()
p = read(HERE / "protocol.json")
v5 = HERE.parent / "crypto_equity_capital_20261110_v5"
original = read(v5 / "results.json")["accounts"]
v3 = read(HERE.parent / "crypto_equity_settlement_20261110_v3/results.json")["accounts"]
parents = [r for r in original if r["market"] == "US" and r["policy"] == "core"] + [
    r for r in v3 if r["market"] == "HK" and r["policy"] == "core" and r["retry_mode"] == "settlement"
]
assert len(parents) == 16
paths = {}
input_hashes = {}
for r in parents:
    bridge = yaml.safe_load((Path(r["run_dir"]) / "data_bridge.yaml").read_text())
    for source in bridge["sources"]:
        file = Path(source["path"])
        digest = sha(file)
        target = HERE / "runtime/reassessment_inputs" / (digest + "_" + file.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            os.link(file, target)
        paths[str(file)] = str(target)
        input_hashes[str(target)] = digest
p.update(
    schema="crypto-equity-campaign-original-reassessment.v1",
    frozen_at_utc=datetime.now(timezone.utc).isoformat(),
    methods=["original"],
    parents=parents,
    expected_accounts=16,
    rules="Exact prior original control signals/configs/inputs, fresh native campaign metrics only. Compare against current equal accounts (prior capital-improved strategies). No parameter/metric changes; legacy monthly decisions remain rejected.",
    reassessment_reason="Correct user-facing complete-trading-cycle win denominator in original return-improvement comparison;baseline campaign rates not yet observed",
    comparison_signal="accounts_v1 equal method vs this original-control batch;native32 primary linear experiment remains separate",
    complete_campaign_gate="Prespecified v6 campaign gate applied as separate re-evaluation;monthly gate reported independently;not retroactive changes to v5.",
)
files = [
    ROOT / f
    for f in [
        "agent/backtest/campaigns.py",
        "agent/backtest/metrics.py",
        "agent/backtest/engines/base.py",
        "agent/backtest/engines/global_equity.py",
        "agent/backtest/engines/us_cash_account.py",
        "agent/backtest/engines/cash_rebalance_retry.py",
        "agent/src/skills/strategy-dev-manager/SKILL.md",
    ]
]
files += [HERE / n for n in ["common.py", "run_reassessment.py", "design_reassessment.py"]]
p["source_hashes"] = {str(f): sha(f) for f in files}
p["input_hashes"] = input_hashes
for file, d in p["source_hashes"].items():
    target = HERE / "runtime/frozen_sources" / (d + "_" + Path(file).name)
    target.write_bytes(Path(file).read_bytes())
save(HERE / "runtime/reassessment_path_map.json", paths)
save(HERE / "reassessment_protocol.json", p)
save(
    HERE / "reassessment_freeze_receipt.json",
    {
        "protocol_sha256": sha(HERE / "reassessment_protocol.json"),
        "original_campaign_rates_seen": 0,
        "expected_new_control_runs": 16,
        "original_signals_fees_cash_actions_unchanged": True,
    },
)
print("REASSESSMENT FROZEN:16original native control runs;no originalcampaignrates seen")
