"""Freeze capital-lifecycle trial without new alpha selection or parameter grids."""

from datetime import datetime, timezone
from pathlib import Path
import yaml
from common import HERE, ROOT, V2, V3, ETF, read, save, sha

strong = HERE.parent / "topk_dropout_native_20261106_v1/runtime/acceleration_filing_v1"
raw = HERE.parent / "broad_price_units_20261105_v1"
assert not (HERE / "protocol.json").exists()
a = read(strong / "accounts.json")
hk = read(V3 / "results.json")["accounts"]
strong_run = Path(a[0]["run_dir"])
candidate = read(strong / "candidate_inputs.json")["acceleration_filing"]
original_sources = yaml.safe_load((strong_run / "data_bridge.yaml").read_text())["sources"]
inputs = [
    raw / "release_subset.parquet",
    raw / "nominal_price_candidates.parquet",
    raw / "normalization_summary.json",
    strong / "accounts.json",
    strong / "results.json",
    strong / "candidate_inputs.json",
    V3 / "results.json",
    V3 / "completion.json",
    V2 / "runtime/inputs_v2/prepared.json",
    ETF / "data.json",
    ETF / "issuer_data.json",
]
inputs += [Path(s["path"]) for s in original_sources]
inputs += [Path(candidate["score_file"]), V2 / "runtime/inputs_v2/factor_tool_receipts.json"]
for path, d in candidate["bridge_inputs"].items():
    assert sha(path) == d, path
for file, d in read(V3 / "completion.json")["evidence_hashes"].items():
    assert sha(file) == d, file
for r in a:
    inputs += [
        Path(r["run_dir"]) / "config.json",
        Path(r["run_dir"]) / "data_bridge.yaml",
        Path(r["run_dir"]) / "artifacts/equity.csv",
        Path(r["run_dir"]) / "artifacts/fills.jsonl",
    ]
v4 = HERE.parent / "crypto_equity_lottery_20261110_v4/runtime/inputs_v4/prepared.json"
inputs.append(v4)
benchprep = read(v4)["markets"]["US"]["full"]["inputs"]
for s in ["SPY.US", "QQQ.US"]:
    inputs.append(Path(benchprep[s]))
benchmark_events = {}
for s in ["SPY.US", "QQQ.US"]:
    benchmark_events[s] = [
        {
            "symbol": s,
            "date": day,
            "kind": "dividend",
            "amount": float(row["amount"]),
            "pay_date": row["pay_date"],
            "source": str(ETF / "issuer_data.json"),
        }
        for day, row in read(ETF / "data.json")["dividends"][s.removesuffix(".US")].items()
        if "2023-03-31" <= day <= "2026-09-30"
    ]
p = {
    "schema": "crypto-equity-capital.v5",
    "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
    "owner": {
        "version": "0.1.18",
        "native": "hypothesis/config/scaffold/SignalEngine/backtest/link/SQLite;prior Registry/factor_analysis receipts retained",
        "local": "existing holdings selector and settlementretry interfaces;new research composition and volume input bridge",
    },
    "policies": {"US": ["core", "benchmark", "aggressive", "retry"], "HK": ["drop1", "drop1retry"]},
    "expected_new_accounts": 48,
    "windows": {
        "US": {
            "full": {"start": "2023-04-03", "end": "2026-09-30"},
            "replay": {"start": "2024-01-02", "end": "2026-09-30"},
        },
        "HK": {
            "full": {"start": "2021-01-04", "end": "2026-09-30"},
            "replay": {"start": "2024-01-02", "end": "2026-09-30"},
        },
    },
    "costs": read(V3 / "protocol.json")["costs"],
    "claim_cases": ["gross", "zero"],
    "hypotheses": {
        "US": "Recycle original unfunded buys after dated sale settlement on strongest existing threefactor actual-held portfolio.",
        "HK": "Reduce elective churn of actual eligible top3 holdings to one replacement/month;test bounded settlementretry separately.",
    },
    "rules": {
        "US": "Original frozen acceleration/filing/momentum signal anddrop1 unchanged;retryTTL5only,originalshare/target/budget caps. BenchmarkSPY/QQQ100samecash/fees/grossbeforetaxdividends.",
        "HK": "Original riskadj252_21 ranking,3names80%budget;keep top2eligibleactual-heldincumbents,fill/replace1;forcedineligibility unlimited;no profit-only hold,leverage or fabricatedfills.",
    },
    "acceptance": "Bothwindows/all4costclaimcases:positiveprofit,CAGRaboveexistingcoreandmarket,drawdown<=35%,winningNAVmonths strictlyaboveexistingcore,>=24months. USmustalsoexceedQQQ. HKmustexceedbothoff/onexistingcore. IndependentOOS remainsmissing evenifhistoricalpass.",
    "factor_evidence": {
        "US": candidate["factor_result"],
        "US_score_file": candidate["score_file"],
        "US_score_sha256": candidate["score_sha256"],
        "HK_prior_native_receipts": str(V2 / "runtime/inputs_v2/factor_tool_receipts.json"),
        "new_factor_selection": False,
        "no_validity_promotion": True,
    },
    "strong_accounts": a,
    "strong_signal": str(strong_run / "code/signal_engine.py"),
    "hk_parents": [r for r in hk if r["market"] == "HK" and r["policy"] in ["core", "benchmark"]],
    "benchmark_inputs": {s: benchprep[s] for s in ["SPY.US", "QQQ.US"]},
    "benchmark_events": benchmark_events,
    "parent_parity_files": [
        "equity.csv",
        "fills.jsonl",
        "target_positions.csv",
        "positions.csv",
        "cash_account_journal.json",
        "corporate_action_journal.json",
    ],
    "limitations": [
        "allhistoryobserved/noindependentOOS;windows overlap",
        "USfixed495cohort notwholemarket;historicalsource/actioncontracts retained",
        "Reported volume restored fromsame pinnedrelease;volume split-unit basis notindependentlyexchange-certified. No unexplainedvolume adjustment or zero fill.",
        "USgross dividends beforetax matchesstrongparent;not priorETF30%withholdingstudy",
        "HKfixed10,current/partialhistoricalboardlots;unsupportedheldactions fail",
        "cashretry/changedcosts canchangefundedholdingsandlaterselection;not merelyfee savings",
        "No new factor discovery;parentIC/IR thresholds notmet remainunmet",
        "No orders,deployment orrunningservicechanges;known prior376nativecases plusprojectsearches",
    ],
    "authorization": "isolatedresearchonly",
    "protected_hashes": read(V3 / "protocol.json")["protected_hashes"],
}
files = [HERE / n for n in ["common.py", "prepare.py", "run_native.py", "hk_signal.py", "freeze.py"]] + [
    Path(p["strong_signal"])
]
files += [
    ROOT / x
    for x in [
        "agent/backtest/engines/base.py",
        "agent/backtest/engines/global_equity.py",
        "agent/backtest/engines/us_cash_account.py",
        "agent/backtest/engines/cash_rebalance_retry.py",
        "agent/backtest/metrics.py",
        "agent/src/tools/backtest_tool.py",
        "agent/src/tools/autopilot_tool.py",
        "agent/src/skills/factor-research/SKILL.md",
        "agent/src/skills/strategy-dev-manager/SKILL.md",
    ]
]
p["source_hashes"] = {str(f): sha(f) for f in files}
p["input_hashes"] = {str(f): sha(f) for f in inputs}
for f, d in p["protected_hashes"].items():
    assert sha(f) == d, f
for f, d in p["source_hashes"].items():
    target = HERE / "runtime/frozen_sources" / (d + "_" + Path(f).name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(Path(f).read_bytes())
save(HERE / "protocol.json", p)
save(
    HERE / "freeze_receipt.json",
    {
        "protocol_sha256": sha(HERE / "protocol.json"),
        "new_account_outcomes_seen": 0,
        "new_accounts": 48,
        "reused_HK_controls": 32,
        "no_parameter_optimization": True,
    },
)
print("FROZEN48nativeaccounts")
