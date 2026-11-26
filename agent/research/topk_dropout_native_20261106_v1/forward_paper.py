"""Seal monthly decisions and advance the isolated native paper pair."""

import argparse
import csv
from datetime import datetime, timezone
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import exchange_calendars as xcals
import pandas as pd
import yaml

from forward_calendar import verify_sealing_window
from paper_next_open import NextOpenStep
from run_native import HERE, ROOT, read, sha
from signal_engine import SignalEngine, TOP_K
from stage_filing_paper import OUT

ARMS = {"candidate": "profile.json", "control": "control_profile.json"}
SOURCE_ROLES = {"prices", "filings", "lifecycle", "actions", "settlement"}
TIME_VARYING_CONFIG = {"end_date", "rebalance_mask", "us_corporate_actions", "us_settlement_dates", "codes"}


def check_files(hashes):
    for file, expected in hashes.items():
        if sha(Path(file)) != expected:
            raise ValueError(f"sealed input changed: {file}")


def write_receipt_once(path, document):
    """Publish an immutable receipt without leaving a partial file after interruption."""
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as file:
        temp = Path(file.name)
        try:
            json.dump(document, file, indent=2, sort_keys=True, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
            os.link(temp, path)
        finally:
            temp.unlink()


def ranked(scores):
    return sorted((name for name in scores if scores[name] > 0), key=lambda name: (-scores[name], name))


def selection(scores, held, targets):
    return {"ranked": ranked(scores), "held": sorted(held), "targets": targets}


def input_prefix(step, through, *, include_signal=True):
    bridge = yaml.safe_load((step.run_dir / "data_bridge.yaml").read_text())["sources"]
    digest = sha256()
    for entry in sorted(bridge, key=lambda row: row["symbol"]):
        if entry["type"] != "csv":
            raise ValueError("forward input must use the sealed local CSV contract")
        with Path(entry["path"]).open(newline="") as file:
            rows = csv.reader(file)
            header = next(rows)
            prefix = [row for row in rows if row[0] <= through]
        if not include_signal:
            columns = [i for i, key in enumerate(header) if key in {"date", "open", "high", "low", "close", "volume", "total_return"}]
            header = [header[i] for i in columns]
            prefix = [[row[i] for i in columns] for row in prefix]
        # A child whose first bar is in a later extension does not alter the prefix.
        if prefix:
            for value in (entry["symbol"], header, prefix):
                digest.update(json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode())
    for key in ("us_corporate_actions", "us_settlement_dates"):
        values = step.config[key]
        prefix = [value for value in values if (value["date"] if isinstance(value, dict) else value) <= through]
        digest.update(json.dumps(prefix, sort_keys=True, separators=(",", ":")).encode())
    return digest.hexdigest()


class PaperPair:
    def __init__(self, root, *, clock=None, read_only=False):
        from src.tools.paper_trade.accounts import PaperAccounts

        self.root = Path(root).resolve()
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        calendar = read(self.root / "calendar.json")
        check_files({
            str(self.root / ARMS["candidate"]): calendar["candidate_profile_sha256"],
            str(self.root / ARMS["control"]): calendar["control_profile_sha256"],
            str(HERE / "protocol_filing_forward.md"): calendar["protocol_sha256"],
        })
        self.profiles = {arm: read(self.root / name) for arm, name in ARMS.items()}
        self.windows = calendar["windows"]
        self.start = calendar["start_on"]
        self.db = self.root / "paper-trading/accounts.db"
        if not self.db.is_file() or any(
            Path(p["database"]) != self.db or p["start_on"] != self.start for p in self.profiles.values()
        ):
            raise ValueError("paper pair is not bound to the isolated ledger")
        candidate, control = self.profiles.values()
        if control["paired_candidate_id"] != candidate["account_id"]:
            raise ValueError("paper control is not bound to the candidate")
        self.store = None if read_only else PaperAccounts(path=self.db, clock=self.clock)
        last_execution = max(window["execution_session"] for window in self.windows.values())
        observation_end = pd.Timestamp(last_execution) + pd.offsets.MonthEnd(0)
        self.schedule = xcals.get_calendar(
            "XNYS", start=self.start, end=observation_end
        ).schedule

    def load(self, bundle, stage, session):
        folder = Path(bundle).resolve()
        manifest = read(folder / "snapshot.json")
        if manifest["scope"] != ("isolated_forward_paper" if self.root == OUT else "historical_rehearsal"):
            raise ValueError("execution bundle has a different evidence scope from the ledger")
        if manifest["stage"] != stage or manifest["through"] != session:
            raise ValueError("wrong bundle stage or coverage session")
        if pd.Timestamp(session) not in self.schedule.index:
            raise ValueError("bundle through date is outside the frozen observation calendar")
        now = pd.Timestamp(self.clock())
        close = self.schedule.at[pd.Timestamp(session), "close"]
        if now < close:
            raise ValueError("paper evidence requires a completed exchange session")
        check_files(manifest["input_sha256"])
        if {row["role"] for row in manifest["sources"]} != SOURCE_ROLES:
            raise ValueError("bundle does not cover all required source classes")
        captures = []
        for row in manifest["sources"]:
            check_files({row["path"]: row["sha256"]})
            observed = pd.Timestamp(row["captured_at_utc"])
            if pd.isna(observed) or observed.tzinfo is None or observed > now:
                raise ValueError(f"invalid capture time for {row['role']}")
            if row["role"] == "prices" and observed < close:
                raise ValueError("quotes were captured before the stated coverage close")
            captures.append(observed)
        steps = {}
        for arm, profile in self.profiles.items():
            run = folder / arm
            step = NextOpenStep(run, self.start, profile=profile["strategy_profile"])
            self.verify_config(profile, step, session, manifest["input_sha256"])
            steps[arm] = step
        return steps, captures, sha(folder / "snapshot.json")

    def verify_config(self, profile, step, session, input_hashes):
        source = Path(profile["source_run"]) / "config.json"
        check_files({str(source): profile["source_config_sha256"]})
        original, actual = read(source), step.config
        fixed = (original.keys() | actual.keys()) - TIME_VARYING_CONFIG
        if any(original.get(key) != actual.get(key) for key in fixed):
            raise ValueError("forward bundle changed the admitted account configuration")
        scheduled = [row["execution_session"] for row in self.windows.values()]
        if actual["end_date"] != session or actual["rebalance_mask"] != scheduled:
            raise ValueError("execution calendar differs from the frozen profile")
        extra = set(actual["codes"]) - set(original["codes"])
        children = {event.get("child") for event in actual["us_corporate_actions"]}
        if not extra <= children or actual["codes"][:len(original["codes"])] != original["codes"]:
            raise ValueError("forward bundle changed the historical security cohort")
        for field in ("us_corporate_actions", "us_settlement_dates"):
            prefix = original[field]
            if actual[field][:len(prefix)] != prefix:
                raise ValueError(f"forward bundle changed the archived {field}")
        if actual["us_settlement_dates"][-1] < session:
            raise ValueError("settlement calendar does not cover the session")
        bridge = step.run_dir / "data_bridge.yaml"
        entries = yaml.safe_load(bridge.read_text())["sources"]
        if len(entries) != len(actual["codes"]) or {e["symbol"] for e in entries} != set(actual["codes"]):
            raise ValueError("native bridge does not contain the frozen symbol set")
        files = [bridge, step.run_dir / "config.json", *(Path(e["path"]) for e in entries)]
        if any(str(file) not in input_hashes for file in files):
            raise ValueError("bundle is missing a hash for a native input")

    def seal(self, bundle, session):
        window = self.windows[session]
        steps, captures, fingerprint = self.load(bundle, "decision", session)
        verify_sealing_window(window, self.clock(), captures)
        dest = self.root / "decisions" / f"{session}.json"
        dest.parent.mkdir(exist_ok=True)
        if dest.exists():
            previous = read(dest)
            if previous["bundle_sha256"] != fingerprint:
                raise ValueError("decision already sealed against different inputs")
            return previous
        decision = pd.Timestamp(session)
        first = session == min(self.windows)
        selections = {}
        signal = SignalEngine()
        for arm, step in steps.items():
            profile = self.profiles[arm]
            account = self.store.get(profile["account_id"])
            if account["last_date"] != session and not (first and account["revision"] == 0):
                raise ValueError("paper ledger must reconcile through the decision date before sealing")
            held = {row["symbol"] for row in account["account_state"]["positions"]}
            frames, _ = step.market_data(decision)
            generated = signal.generate(frames)
            scores = {symbol: series.get(decision, 0.0) for symbol, series in generated.items()}
            targets = signal.select_rebalance_targets(scores, held)
            if len(targets) != TOP_K:
                raise ValueError("too few eligible targets in the admitted decision")
            selections[arm] = {"account_id": account["id"], **selection(scores, held, targets)}
        if set(selections["candidate"]["ranked"]) != set(selections["control"]["ranked"]):
            raise ValueError("candidate and control do not have the same decision universe")
        prefixes = {arm: input_prefix(step, session) for arm, step in steps.items()}
        now = self.clock()
        verify_sealing_window(window, now, captures)
        evidence = {
            "window": window,
            "sealed_at_utc": now.isoformat(),
            "bundle_sha256": fingerprint,
            "capture_times": [value.isoformat() for value in captures],
            "input_prefix_sha256": prefixes,
            "arms": selections,
        }
        write_receipt_once(dest, evidence)
        return evidence

    def advance(self, bundle, session):
        steps, _, fingerprint = self.load(bundle, "execution", session)
        decisions = {}
        for day, window in self.windows.items():
            if window["execution_session"] <= session:
                path = self.root / "decisions" / f"{day}.json"
                if not path.is_file():
                    raise ValueError(f"missing pre-open decision: {day}")
                evidence = read(path)
                if evidence["window"] != window:
                    raise ValueError("decision window does not match exchange schedule")
                verify_sealing_window(window, evidence["sealed_at_utc"], evidence["capture_times"])
                for arm, step in steps.items():
                    if input_prefix(step, day) != evidence["input_prefix_sha256"][arm]:
                        raise ValueError(f"execution inputs rewrote the sealed decision prefix: {arm} {day}")
                decisions[window["execution_session"]] = evidence
        attempt = self.root / "execution" / f"{session}.json"
        attempt.parent.mkdir(exist_ok=True)
        binding = {"bundle_sha256": fingerprint, "market_prefix_sha256": {
            arm: input_prefix(step, session, include_signal=False) for arm, step in steps.items()
        }, "decision_sha256": {
            day: sha(self.root / "decisions" / f"{day}.json")
            for day, window in self.windows.items() if window["execution_session"] in decisions
        }}
        if attempt.exists() and read(attempt) != binding:
            raise ValueError("cannot retry the paper pair with different execution inputs")

        expected_dates = self.schedule.loc[self.start:session].index.strftime("%Y-%m-%d").tolist()
        prepared = {}
        results = {}
        for arm, step in steps.items():
            profile = self.profiles[arm]
            account = self.store.get(profile["account_id"])

            def verify_selection(timestamp, scores, held, targets, *, arm=arm, account_id=account["id"]):
                day = timestamp.date().isoformat()
                sealed = decisions[day]["arms"][arm]
                current = selection(scores, held, targets)
                universe = set(sealed["ranked"])
                if (
                    sealed["account_id"] != account_id
                    or sealed["ranked"] != current["ranked"]
                    or sealed["targets"] != current["targets"]
                    or universe.intersection(sealed["held"]) != universe.intersection(held)
                ):
                    raise ValueError(f"native order targets differ from the pre-open seal: {arm} {day}")
                # An ineligible delivered security cannot change the selector.
                # Retain the actual holdings and native action journal for audit.
                return {
                    "date": day, "targets": targets, "sealed_holdings": sealed["held"],
                    "holdings_at_open": current["held"],
                    "out_of_universe_holding_changes": sorted(set(sealed["held"]).symmetric_difference(held)),
                }

            step.execution_check = verify_selection
            if account["last_date"] and account["last_date"] >= session:
                if account["last_date"] != session or not attempt.exists():
                    raise ValueError("requested date is behind the paired ledger")
                results[arm] = {"account": account, "committed": False, "already_current": True}
                continue
            if account["last_date"]:
                committed = read(self.root / "execution" / f"{account['last_date']}.json")
                if input_prefix(step, account["last_date"], include_signal=False) != committed["market_prefix_sha256"][arm]:
                    raise ValueError("forward inputs rewrote a previously committed session")
            history = self.store.history(account["id"])
            prior_dates = [row["date"] for revision in history for row in revision["nav_series"]]
            start = pd.Timestamp(account["last_date"]) + pd.Timedelta(days=1) if history else pd.Timestamp(self.start)
            preview = json.loads(step({
                "account_id": account["id"], "account_state": account["account_state"], "market": "us",
                "from_date": str(start.date()), "to_date": session, "strategy_path": profile["strategy_profile"],
                "fee_model": account["fee_model"],
            }))
            dates = prior_dates + [row["date"] for row in preview.get("nav_series", ())]
            if "code" in preview or dates != expected_dates:
                raise ValueError("native execution preview does not cover all completed sessions")
            prepared[arm] = (account, step, profile["strategy_profile"])
        if not attempt.exists():
            write_receipt_once(attempt, binding)
        for arm, (account, step, profile_name) in prepared.items():
            store = type(self.store)(path=self.db, step=step, clock=self.clock)
            result = store.advance(
                account["id"], expected_revision=account["revision"], to_date=session, strategy_path=profile_name
            )
            if not result["committed"]:
                raise ValueError("native paper step did not commit")
            results[arm] = result
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("seal", "advance"))
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--session", required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "agent"))
    pair = PaperPair(OUT)
    with (OUT / "forward-pair.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        result = getattr(pair, args.action)(args.bundle, args.session)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
