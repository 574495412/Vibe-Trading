"""Freeze one native settlement retry contract, with an exact default-off control."""

from datetime import datetime, timezone

from common import HERE, ROOT, V2, read, save, sha


def main():
    if (HERE / "protocol.json").exists():
        raise FileExistsError("Preserve frozen retry research")
    parent = read(V2 / "protocol_v2.json")
    completion = read(V2 / "completion.json")
    for file, digest in completion["evidence_hashes"].items():
        assert sha(file) == digest, file
    preserved = read(HERE / "prior_source_preservation.json")
    assert preserved["parent_protocol_sha256"] == sha(V2 / "protocol_v2.json")
    for row in preserved["copies"].values():
        assert sha(row["snapshot"]) == row["sha256"]
    protocol = dict(parent)
    protocol.update(schema="crypto-equity-settlement.v3", frozen_at_utc=datetime.now(timezone.utc).isoformat(),
        parent_protocol_sha256=sha(V2 / "protocol_v2.json"), parent_prepared_sha256=sha(V2 / "runtime/inputs_v2/prepared.json"),
        parent_accounts=read(V2 / "runtime/accounts_v1/accounts.json"),
        expected_accounts=160, retry_modes={"off": 0, "settlement": 5},
        default_off_parity_files=["equity.csv", "fills.jsonl", "target_positions.csv", "positions.csv", "trades.csv", "metrics.csv", "cash_account_journal.json", "corporate_action_journal.json"],
        research_candidates=["core", "strength", "slots"],
        execution_hypothesis="Retry only original unfilled native buy quantities lost to cash fitting while dated sale proceeds are locked. Original targetweights and totalbudget cap retries at later observed opens; no newalpha/selector, no sale/reduction retry and no daily drift rebalance. TTL5subsequent supplied exchange sessions;new scheduled target/non-dividendaction/stop/terminal/expiry cancels. Native whole-share/lot/capacity/cash/fee/unknown-action guards remain.",
        retry_acceptance={"technical": "all80default-off native accounts byte-identical on8primaryartifacts to their sealedparent;everyonretry auditedagainstoriginalquantity,cashrelease,TTL,targetcaps,actualfillsandcancellations",
            "economic": "inbothfull/replaywindows andall4cost/claimcases:positiveprofit,CAGRabovefaircoreandmarketbenchmark,maxdrawdown<=35%,profitablemonthlyNAVshareabovefaircore,>=24months. Forretrycore faircore/benchmarkareoffcore/offbenchmark;othercandidatescompareagainstsettlementcore/settlementbenchmarkandmustalsoexceedoffcore. Strongestsimplecontrols separatelydisclosed.",
            "scope": "NoresultbasedTTL/weight/windowchanges.Historicalpassonly;independentOOS,paper/liveapprovalnotestablished."})
    protocol["owner"] = dict(parent["owner"], local=parent["owner"]["local"] + "; boundednativecashretrymodule andtwoBaseEnginehooks")
    protocol["factor_diagnostics"] = "No newfactor/combination;reuseexactparent Registry features and24actualfactor_analysisreceipts. Failed/insufficient diagnostics preserved. No factor validity promotion."
    protocol["limitations"] = parent["limitations"] + ["T+1/T+2 datedcashreleaseafterclose is a frozenconservative model,not actualcustodyproof", "originalsharecaps andTTL may leavefundedcashidle afterretry;nonewquantitytargets"]
    files = [ROOT / p for p in ["agent/backtest/engines/base.py", "agent/backtest/engines/us_cash_account.py",
        "agent/backtest/engines/cash_rebalance_retry.py", "agent/backtest/engines/global_equity.py", "agent/backtest/metrics.py",
        "agent/backtest/loaders/local_loader.py", "agent/backtest/runner.py", "agent/src/core/runner.py", "agent/src/tools/backtest_tool.py",
        "agent/src/tools/autopilot_tool.py", "agent/src/skills/factor-research/SKILL.md", "agent/src/skills/strategy-dev-manager/SKILL.md"]]
    files += [HERE / p for p in ["common.py", "signal_engine.py", "run_native.py", "freeze.py"]]
    protocol["source_hashes"] = {str(p): sha(p) for p in files}
    protocol["source_snapshots"] = {}
    for file, digest in protocol["source_hashes"].items():
        from pathlib import Path
        path = HERE / "runtime/frozen_sources" / (digest + "_" + Path(file).name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Path(file).read_bytes())
        protocol["source_snapshots"][file] = str(path)
    for file, digest in protocol["protected_hashes"].items():
        assert sha(file) == digest
    save(HERE / "protocol.json", protocol)
    save(HERE / "freeze_receipt.json", {"protocol_sha256": sha(HERE / "protocol.json"), "new_retry_economic_results_seen": 0,
        "ttl_candidates": [5], "frozen_account_count": 160, "default_off_parent_count": 80,
        "parent_factor_receipts_sha256": read(V2 / "runtime/inputs_v2/prepared.json")["factor_receipts_sha256"]})
    print("FROZEN160cases", sha(HERE / "protocol.json"))


if __name__ == "__main__":
    main()
