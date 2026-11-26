"""Create one predeclared complete-cycle/conviction allocation experiment."""

import ast
from datetime import datetime, timezone
from pathlib import Path
import os
from common import HERE, ROOT, read, save, sha

V5 = HERE.parent / "crypto_equity_capital_20261110_v5"
assert not (HERE / "protocol.json").exists()
prior = read(V5 / "completion.json")
for file, d in prior["evidence_hashes"].items():
    assert sha(file) == d, file
old = read(V5 / "protocol.json")
rows = read(V5 / "results.json")["accounts"]
prep = read(V5 / "runtime/inputs_v1/prepared.json")
for file, d in old["input_hashes"].items():
    assert sha(file) == d, file
p = {
    "schema": "crypto-equity-campaign.v6",
    "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
    "owner": {
        "version": "0.1.18",
        "native": "Registry/factor_analysis prior receipts -> hypothesis/config/scaffold/SignalEngine/backtest/link/actualSQLite bench",
        "local": "new additive native campaign reporter; existing holdingselector/cashretry; rank-based capital allocation is local adaptation,not originalNFI formula",
    },
    "windows": old["windows"],
    "costs": old["costs"],
    "claim_cases": old["claim_cases"],
    "methods": ["equal", "linear"],
    "expected_accounts": 32,
    "rules": "Unchanged alpha/pool/actual-fundedholdings monthlydrop1. US10names100%,HK3names80%,nativeTTL5/volume.001/fees/actions unchanged. Linearweights proportional to positive lagged rankstrength of chosen names,waterfilled at2*equalweight cap;no leverage/threshold fit,new factor or parametergrid.",
    "campaign_gate": "Every both-window/cost/claim case: positiveprofit,netcalendarCAGR above matched equal and all known samecontract corecandidates,DD<=35%,completecampaign evidence,0open/0unclassified,nonemptyclosedcampaigns,net_campaign_win_rate strictly above equal,>=24months. Price/tradingPnL excludes nontradecash;terminalclosesincluded.",
    "monthly_gate": "Preserve prior criterion independently: same economic gates plus positive NAVmonths/allmonths strictly above equal. No old rejection overwritten or independent validation claim.",
    "metric_preference": "Optional user clarification pending; report both independent gates. No selected gate may be chosen from outcomes.",
    "factor_evidence": old["factor_evidence"],
    "new_factor_selection": False,
    "parents": [
        r
        for r in rows
        if (r["market"] == "US" and r["policy"] == "retry") or (r["market"] == "HK" and r["policy"] == "drop1retry")
    ],
    "known_candidates": rows + read(V5 / "results.json")["reused_HK_controls"],
    "parent_protocol_sha256": sha(V5 / "protocol.json"),
    "parent_completion_sha256": sha(V5 / "completion.json"),
    "metric_protocol_sha256": sha(HERE / "metric_protocol.json"),
    "financial_parity_files": [
        "equity.csv",
        "fills.jsonl",
        "target_positions.csv",
        "positions.csv",
        "cash_account_journal.json",
        "corporate_action_journal.json",
        "trades.csv",
    ],
    "limitations": old["limitations"]
    + [
        "424priorgoalaccounts+projectsearches known;32currentaccountsnotindependent",
        "campaignstatistics describe complete tradingcycles,not NAVmonths or totaldividend-inclusive economics",
        "Small correlated campaign counts/overlapping windows are not statistical proof of superiorfuturewin probability",
        "No live/paper deployment orrunningservicechanges;old monthlyfailedrecords retained",
    ],
    "protected_hashes": old["protected_hashes"],
}
assert len(p["parents"]) == 16
# All parent paths stay immutable. New hardlink names are only used for reading.
folder = HERE / "runtime/inputs_v1"
folder.mkdir(parents=True, exist_ok=False)
local = {}
for key, file in prep["input_hashes"].items():
    oldpath = Path(key)
    if oldpath.suffix != ".csv":
        continue
    target = folder / oldpath.relative_to(V5 / "runtime/inputs_v1")
    target.parent.mkdir(parents=True, exist_ok=True)
    os.link(oldpath, target)
    local[str(oldpath)] = str(target)
save(folder / "path_map.json", local)
helper = (HERE / "allocation.py").read_text().split("import math", 1)[1]
for market in ["US", "HK"]:
    parent = next(r for r in p["parents"] if r["market"] == market)
    code = (Path(parent["run_dir"]) / "code/signal_engine.py").read_text()
    budget = 1.0 if market == "US" else 0.8
    original = (
        "return dict.fromkeys(protected.union(additions), 1.0 / TOP_K)"
        if market == "US"
        else "return dict.fromkeys(protected.union(additions), BUDGET / TOP_K)"
    )
    assert original in code
    replacement = f"""selected = protected.union(additions)
        if ALLOCATION == "equal":
            return dict.fromkeys(selected, {budget!r} / TOP_K)
        return capped_rank_weights(scores, selected, {budget!r}, TOP_K)"""
    code = 'import math\nALLOCATION = "equal"\n' + code.replace(original, replacement) + helper
    ast.parse(code)
    (HERE / (market.lower() + "_signal.py")).write_text(code)
# Sources are frozen only after all strategy code is concrete and inspectable.
files = [
    ROOT / f
    for f in [
        "agent/backtest/campaigns.py",
        "agent/backtest/metrics.py",
        "agent/backtest/engines/base.py",
        "agent/backtest/engines/global_equity.py",
        "agent/backtest/engines/us_cash_account.py",
        "agent/backtest/engines/cash_rebalance_retry.py",
        "agent/src/tools/backtest_tool.py",
        "agent/src/tools/autopilot_tool.py",
        "agent/src/skills/factor-research/SKILL.md",
        "agent/src/skills/strategy-dev-manager/SKILL.md",
    ]
]
files += [
    HERE / n for n in ["common.py", "allocation.py", "us_signal.py", "hk_signal.py", "design.py", "run_native.py"]
]
p["source_hashes"] = {str(f): sha(f) for f in files}
p["input_hashes"] = {file: sha(file) for file in local.values()}
p["source_learning"] = {
    str(ROOT.parent / "freqtrade/research/crypto/nfi_strength_allocation_20261107/StrengthAllocation.py"): sha(
        ROOT.parent / "freqtrade/research/crypto/nfi_strength_allocation_20261107/StrengthAllocation.py"
    ),
    str(ROOT.parent / "freqtrade/research/crypto/nfi_truth_audit_20261109/DIAGNOSTIC.md"): sha(
        ROOT.parent / "freqtrade/research/crypto/nfi_truth_audit_20261109/DIAGNOSTIC.md"
    ),
}
for file, d in p["source_hashes"].items():
    target = HERE / "runtime/frozen_sources" / (d + "_" + Path(file).name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(Path(file).read_bytes())
for file, d in p["protected_hashes"].items():
    assert sha(file) == d, file
save(HERE / "protocol.json", p)
save(
    HERE / "freeze_receipt.json",
    {
        "protocol_sha256": sha(HERE / "protocol.json"),
        "new_campaign_outcomes_seen": 0,
        "new_allocation_outcomes_seen": 0,
        "accounts": 32,
        "fresh_equal_controls": 16,
        "parameter_optimization": False,
    },
)
print("FROZEN32nativeaccounts;no newcampaign/allocation outcomes seen")
