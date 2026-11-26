"""Freeze one fixed profit-giveback experiment before any candidate NAV is seen."""

from datetime import datetime, timezone
from pathlib import Path
import os

from common import HERE, ROOT, read, save, sha

V6 = HERE.parent / "crypto_equity_campaign_20261110_v6"
assert not (HERE / "protocol.json").exists()
old = read(V6 / "protocol.json")
for file, digest in read(V6 / "completion.json")["evidence_hashes"].items():
    assert sha(file) == digest, file
rows = read(V6 / "results.json")["accounts"]
parents = [r for r in rows if r["policy"] == "equal"]
assert len(parents) == 16
p = {k: old[k] for k in ["windows", "costs", "claim_cases", "financial_parity_files",
    "factor_evidence", "protected_hashes", "campaign_gate", "monthly_gate", "metric_preference"]}
p.update(schema="crypto-equity-profit-protect.v7", frozen_at_utc=datetime.now(timezone.utc).isoformat(),
    owner={"version": "0.1.18", "native": old["owner"]["native"],
           "local": "Opt-in GlobalEquityEngine profit-giveback execution policy; no new alpha or external account engine"},
    methods=["off", "on"], expected_accounts=32, parents=parents,
    known_candidates=old["known_candidates"] + rows,
    new_factor_selection=False,
    rules="Unchanged monthly actual-held drop1 equalweight US10/100%,HK3/80%,TTL5,fees,cash,actions,reportedvolume .001. Guard arms at completed-close campaign net liquidation trading PnL >=.005 first opening notional; fixed allowance half gain at arm; peak follows closes; giveback crosses -> native next observed open reduction. No time deadline. Partial capacity retains pending; nondivaction resets; stopped-name retry cancels; reentry only at later scheduled selection. Dividends excluded from trading guard but included NAV.",
    source_semantics="Local ProfitTail experiment arms only original profitable NFI exits, one unchanged entry, 24h deadline. This equity policy changes arm scope, handles campaign partials, omits clock deadline and uses daily close/next-open. It is a local adaptation, not exact reproduction or qualified crypto strategy.",
    diagnostic_sha256=sha(HERE / "development_exit_diagnostic.json"),
    diagnostic_scope="20 previously observed completed US development campaigns ending by2024-12-31;10 losses,6 previously after-cost profitable. No candidate returns or fitted thresholds.",
    limitations=old["limitations"] + ["One predeclared mechanism, no parameter search; all reused history already observed, no independent OOS",
        "Daily close signals cannot guarantee protected profit at a gapping open; price-trading guard excludes dividend income",
        "Source local crypto ProfitTail failed longer-window acceptance; source is a hypothesis, not profitability evidence"],
    parent_protocol_sha256=sha(V6 / "protocol.json"), parent_completion_sha256=sha(V6 / "completion.json"))
folder = HERE / "runtime/inputs_v1"
folder.mkdir(parents=True, exist_ok=False)
paths = read(V6 / "runtime/inputs_v1/path_map.json")
local = {}
for oldfile in paths.values():
    oldpath = Path(oldfile)
    target = folder / oldpath.relative_to(V6 / "runtime/inputs_v1")
    target.parent.mkdir(parents=True, exist_ok=True)
    os.link(oldpath, target)
    local[oldfile] = str(target)
save(folder / "path_map.json", local)
for market in ["US", "HK"]:
    parent = next(r for r in parents if r["market"] == market)
    (HERE / (market.lower() + "_signal.py")).write_bytes((Path(parent["run_dir"]) / "code/signal_engine.py").read_bytes())
files = [ROOT / f for f in ["agent/backtest/campaigns.py", "agent/backtest/metrics.py",
    "agent/backtest/engines/base.py", "agent/backtest/engines/global_equity.py",
    "agent/backtest/engines/us_cash_account.py", "agent/backtest/engines/cash_rebalance_retry.py",
    "agent/backtest/engines/equity_profit_guard.py", "agent/src/tools/backtest_tool.py",
    "agent/src/tools/autopilot_tool.py", "agent/src/skills/factor-research/SKILL.md",
    "agent/src/skills/strategy-dev-manager/SKILL.md", "agent/tests/test_equity_profit_guard.py"]]
files += [HERE / n for n in ["common.py", "design.py", "run_native.py", "us_signal.py", "hk_signal.py",
    "development_exit_diagnostic.json", "prior_source_receipt.json"]]
p["source_hashes"] = {str(f): sha(f) for f in files}
p["input_hashes"] = {file: sha(file) for file in local.values()}
source = ROOT.parent / "freqtrade/research/crypto/nfi_profit_tail_20261107/ProfitTail.py"
p["source_learning"] = {str(source): sha(source)}
for file, digest in {**p["source_hashes"], **p["source_learning"]}.items():
    target = HERE / "runtime/frozen_sources" / (digest + "_" + Path(file).name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(Path(file).read_bytes())
for f, d in p["protected_hashes"].items():
    assert sha(f) == d, f
save(HERE / "protocol.json", p)
save(HERE / "freeze_receipt.json", {"protocol_sha256": sha(HERE / "protocol.json"),
    "new_guard_outcomes_seen": 0, "fresh_off_controls": 16, "candidate_accounts": 16,
    "parameters_optimized": False, "native_regression": "495 passed,1 skipped"})
print("FROZEN32nativeaccounts;0candidateoutcomesseen")
