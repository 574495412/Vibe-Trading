"""Create and inspect the isolated, real-clock native filing-overlay ledger."""

import argparse
from datetime import timedelta
import json
from pathlib import Path
import sys

from paper_next_open import NextOpenStep, PROFILE
from run_native import HERE, ROOT, read, save, sha

OUT = HERE / "runtime/paper_filing_forward_v1"
LABEL = "US filing overlay forward paper"
CONTROL_LABEL = "US 12–1 forward paper control"
CONTROL_PROFILE = "momentum-12-1-next-open-v1"


def stage_control(db, profile, source_config, account_store):
    recorded = read(HERE / "runtime/factor_round_1_holx_ea/accounts.json")
    historical = next(row for row in recorded if row["key"] == "drop1_standard_gross")
    if historical["bench"]["status"] != "recorded":
        raise ValueError("control bench is unavailable")
    run = Path(historical["run_dir"])
    control_config = read(run / "config.json")
    labels = {"artifact_id", "output_dir", "strategy_name", "name", "strategy_id"}
    if any(control_config.get(key) != source_config.get(key) for key in (control_config.keys() | source_config.keys()) - labels):
        raise ValueError("control configuration differs from the candidate")
    path = OUT / "control_profile.json"
    step = NextOpenStep(run, profile["start_on"], profile=CONTROL_PROFILE)
    if path.exists():
        control = read(path)
        if control["source_config_sha256"] != sha(run / "config.json"):
            raise ValueError("control configuration changed")
        return account_store.get(control["account_id"]), control

    tomorrow = account_store._now("us").date() + timedelta(days=1)
    while tomorrow.weekday() >= 5:
        tomorrow += timedelta(days=1)
    if tomorrow.isoformat() != profile["start_on"]:
        raise ValueError("paired control cannot be opened at the same real-clock start")
    store = type(account_store)(path=db, step=step)
    accounts = [account for account in store.list() if account["label"] == CONTROL_LABEL]
    if len(accounts) > 1:
        raise ValueError("multiple control accounts already exist")
    account = accounts[0] if accounts else store.create(
        label=CONTROL_LABEL, market="us", account_state={"cash": control_config["initial_cash"]}, start="next_session"
    )
    if account["start_on"] != profile["start_on"] or account["revision"] or store.history(account["id"]):
        raise ValueError("control account does not match the unadvanced candidate")
    control = {
        **profile,
        "account_id": account["id"],
        "paired_candidate_id": profile["account_id"],
        "strategy_profile": CONTROL_PROFILE,
        "source_run": str(run),
        "source_config_sha256": sha(run / "config.json"),
        "source_bench_artifact_id": historical["artifact_id"],
    }
    save(path, control)
    return account, control


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "status", "create-control"))
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "agent"))
    from src.tools.paper_trade.accounts import PaperAccounts

    admitted = HERE / "runtime/factor_round_7/admission.json"
    replay_file = HERE / "runtime/paper_filing_replay_v2/verification.json"
    candidate = read(admitted)["candidates"]["filing_overlay"]
    if not (candidate["paper_eligible"] and candidate["account_gate_pass"]):
        raise ValueError("historical candidate has not passed admission")
    scenario = next(row for row in candidate["scenarios"] if row["cost"] == "standard" and row["claim"] == "gross")
    run = Path(scenario["account"]["run_dir"])
    replay = read(replay_file)
    if not (
        replay["same_native_fill_cash_position_and_nav_evidence"]
        and replay["process_restart_between_revisions"]
        and replay["stale_revision_rejected"]
        and read(replay_file.with_name("account.json"))["run_dir"] == str(run)
    ):
        raise ValueError("persistent historical replay has not passed for this profile")
    metadata = read(admitted.with_name("candidate_inputs.json"))["filing_overlay"]
    if any(sha(Path(path)) != expected for path, expected in metadata["bridge_inputs"].items()):
        raise ValueError("admitted input changed")

    db = OUT / "paper-trading/accounts.db"
    profile_path = OUT / "profile.json"
    config = read(run / "config.json")
    if args.action == "create":
        OUT.mkdir(parents=True, exist_ok=False)
        step = NextOpenStep(run, config["end_date"])
        store = PaperAccounts(path=db, step=step)
        account = store.create(
            label=LABEL,
            market="us",
            account_state={"cash": config["initial_cash"]},
            start="next_session",
        )
        save(
            profile_path,
            {
                "account_id": account["id"],
                "database": str(db),
                "strategy_profile": PROFILE,
                "mode": "isolated_forward_paper",
                "cost": "standard",
                "unknown_receivable_value": "gross",
                "source_run": str(run),
                "source_config_sha256": sha(run / "config.json"),
                "source_admission_sha256": sha(admitted),
                "historical_replay_sha256": sha(replay_file),
                "execution_clock": "next_session_open",
                "start_on": account["start_on"],
                "admitted_data_through": config["end_date"],
                "forward_advance_enabled": False,
                "reason": "awaiting a separately admitted forward session bundle",
            },
        )
    else:
        profile = read(profile_path)
        if not db.is_file() or profile["source_config_sha256"] != sha(run / "config.json"):
            raise ValueError("paper store or qualified configuration is unavailable")
        step = NextOpenStep(run, profile["start_on"])
        store = PaperAccounts(path=db, step=step)
        account = store.get(profile["account_id"])
        if account["revision"] or store.history(account["id"]):
            raise ValueError("staged forward ledger has unexpected revisions")
        if account["account_state"] != {"cash": config["initial_cash"], "positions": []}:
            raise ValueError("staged forward ledger has unexpected balance or positions")
        if args.action == "create-control":
            control, control_profile = stage_control(db, profile, config, store)
            print(json.dumps({"account": control, "profile": control_profile}, indent=2))
            return
    print(json.dumps({"account": account, "profile": read(profile_path)}, indent=2))


if __name__ == "__main__":
    main()
