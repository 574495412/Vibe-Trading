"""Exercise pre-open sealing and pair recovery on real historical bars with a replay clock."""

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
from pathlib import Path
import sys
from unittest.mock import patch

import pandas as pd
import yaml

from forward_calendar import decision_windows
from forward_paper import ARMS, PaperPair, SOURCE_ROLES
from run_native import HERE, ROOT, read, save, sha
from stage_filing_paper import OUT

START = "2023-04-03"
MONTH_END = "2023-04-28"
TRADE = "2023-05-01"
SECOND_MONTH_END = "2023-05-31"
SECOND_TRADE = "2023-06-01"
SECOND_THROUGH = "2023-06-06"
FIXTURE_CHILD = "FIXTURECHILD.US"


def setup(out, opening_distribution=False):
    from src.tools.paper_trade.accounts import PaperAccounts

    out.mkdir(exist_ok=False)
    if opening_distribution:
        save(out / "opening_distribution_fixture.json", {
            "test_only": True, "parent": "FSLR.US", "child": FIXTURE_CHILD,
            "date": SECOND_TRADE, "ratio": 1, "prices": "FSLR historical bar reused for the fictional child",
        })
    db = out / "paper-trading/accounts.db"
    store = PaperAccounts(path=db, clock=lambda: datetime(2023, 4, 3, 12, tzinfo=timezone.utc))
    windows = decision_windows(START, "2023-05-31")
    profiles = {}
    for arm, file in ARMS.items():
        profile = read(OUT / file)
        account = store.create(label=f"Historical rehearsal {arm}", market="us", account_state={"cash": 10000})
        profile.update(account_id=account["id"], database=str(db), start_on=START)
        if arm == "control":
            profile["paired_candidate_id"] = profiles["candidate"]["account_id"]
        profiles[arm] = profile
        save(out / file, profile)
    save(out / "calendar.json", {
        "start_on": START,
        "protocol_sha256": sha(HERE / "protocol_filing_forward.md"),
        "candidate_profile_sha256": sha(out / ARMS["candidate"]),
        "control_profile_sha256": sha(out / ARMS["control"]),
        "windows": windows,
    })
    for name, stage, session, capture in [
        ("decision", "decision", MONTH_END, "2023-04-28T20:10:00+00:00"),
        ("execution", "execution", TRADE, "2023-05-01T20:40:00+00:00"),
        ("second_valuation", "execution", SECOND_MONTH_END, "2023-05-31T20:40:00+00:00"),
        ("second_decision", "decision", SECOND_MONTH_END, "2023-05-31T20:40:00+00:00"),
        ("second_execution", "execution", SECOND_THROUGH, "2023-06-06T20:40:00+00:00"),
    ]:
        bundle = out / name
        bundle.mkdir()
        receipt = bundle / "historical_rehearsal.json"
        save(receipt, {"archive_only": True, "clock_is_historical_fixture": True, "through": session})
        hashes = {}
        for arm, profile in profiles.items():
            historical = Path(profile["source_run"])
            run = bundle / arm
            (run / "code").mkdir(parents=True)
            (run / "inputs").mkdir()
            signal_path = run / "code/signal_engine.py"
            signal_path.write_bytes((historical / "code/signal_engine.py").read_bytes())
            config = read(historical / "config.json")
            config.update(end_date=session, rebalance_mask=[w["execution_session"] for w in windows.values()])
            bridge = yaml.safe_load((historical / "data_bridge.yaml").read_text())
            if name == "second_execution" and opening_distribution:
                parent = next(e for e in bridge["sources"] if e["symbol"] == "FSLR.US")
                bridge["sources"].append({**parent, "symbol": FIXTURE_CHILD})
                config["codes"].append(FIXTURE_CHILD)
                config["us_corporate_actions"].append({
                    "symbol": "FSLR.US", "kind": "distribution", "date": SECOND_TRADE,
                    "child": FIXTURE_CHILD, "ratio": 1.0, "source": "synthetic opening distribution test",
                })
            save(run / "config.json", config)
            for entry in bridge["sources"]:
                path = run / "inputs" / f"{entry['symbol']}.csv"
                with Path(entry["path"]).open() as source, path.open("w", newline="") as output:
                    rows = csv.reader(source)
                    writer = csv.writer(output)
                    header = next(rows)
                    writer.writerow(header)
                    features = [i for i, key in enumerate(header) if key.startswith("score_") or key == "eligible"]
                    previous = None
                    for row in rows:
                        if row[0] > session:
                            break
                        if entry["symbol"] == FIXTURE_CHILD:
                            if row[0] < SECOND_TRADE:
                                continue
                            for i in features:
                                row[i] = "0" if header[i] == "eligible" else ""
                        if name == "second_valuation" and row[0] == session and previous:
                            # The close valuation commits before this month's new
                            # scores are accepted for the next opening auction.
                            for i in features:
                                row[i] = previous[i]
                        writer.writerow(row)
                        previous = row
                entry["path"] = str(path)
                hashes[str(path)] = sha(path)
            bridge_path = run / "data_bridge.yaml"
            bridge_path.write_text(yaml.safe_dump(bridge))
            save(run / "research_provenance.json", {
                "config_sha256": sha(run / "config.json"),
                "bridge_sha256": sha(bridge_path),
            })
            for path in (run / "config.json", bridge_path):
                hashes[str(path)] = sha(path)
        save(bundle / "snapshot.json", {
            "scope": "historical_rehearsal",
            "stage": stage,
            "through": session,
            "input_sha256": hashes,
            "sources": [
                {"role": role, "path": str(receipt), "sha256": sha(receipt), "captured_at_utc": capture}
                for role in sorted(SOURCE_ROLES)
            ],
        })


def reject(action, message):
    try:
        action()
    except ValueError as exc:
        if message not in str(exc):
            raise
    else:
        raise AssertionError(f"accepted invalid attempt: {message}")


def run_phase(out, phase):
    from src.tools.paper_trade.accounts import PaperAccounts

    settle = datetime(2023, 5, 1, 21, tzinfo=timezone.utc)
    if phase == "interrupt":
        pair = PaperPair(out, clock=lambda: settle)
        reject(lambda: pair.advance(out / "execution", TRADE), "missing pre-open decision")
        reject(lambda: pair.seal(out / "decision", MONTH_END), "outside the close-to-next-open")
        before_open = datetime(2023, 5, 1, 13, 29, 59, tzinfo=timezone.utc)
        opening = datetime(2023, 5, 1, 13, 30, tzinfo=timezone.utc)
        readings = iter((before_open, before_open, opening))
        pair = PaperPair(out, clock=lambda: next(readings))
        reject(lambda: pair.seal(out / "decision", MONTH_END), "outside the close-to-next-open")
        assert not (out / "decisions" / f"{MONTH_END}.json").exists()
        pair = PaperPair(out, clock=lambda: datetime(2023, 4, 28, 22, tzinfo=timezone.utc))
        sealed = pair.seal(out / "decision", MONTH_END)
        assert sealed == pair.seal(out / "decision", MONTH_END)
        pair = PaperPair(out, clock=lambda: settle)
        manifest_path = out / "execution/snapshot.json"
        manifest_bytes = manifest_path.read_bytes()
        changed = out / "execution/candidate/inputs/AAPL.US.csv"
        original_bytes = changed.read_bytes()
        rows = list(csv.reader(original_bytes.decode().splitlines()))
        for row in rows:
            if row[0] == MONTH_END:
                row[1] = str(float(row[1]) * 1.01)
                break
        else:
            raise AssertionError("rehearsal price row is missing")
        try:
            with changed.open("w", newline="") as file:
                csv.writer(file).writerows(rows)
            manifest = read(manifest_path)
            manifest["input_sha256"][str(changed)] = sha(changed)
            save(manifest_path, manifest)
            reject(lambda: pair.advance(out / "execution", TRADE), "rewrote the sealed decision prefix")
        finally:
            changed.write_bytes(original_bytes)
            manifest_path.write_bytes(manifest_bytes)
        original = PaperAccounts.advance
        control_id = pair.profiles["control"]["account_id"]

        def interrupt_after_candidate(store, account_id, **kwargs):
            if account_id == control_id:
                raise ValueError("rehearsal interruption")
            return original(store, account_id, **kwargs)

        with patch.object(PaperAccounts, "advance", interrupt_after_candidate):
            reject(lambda: pair.advance(out / "execution", TRADE), "rehearsal interruption")
        assert pair.store.get(pair.profiles["candidate"]["account_id"])["revision"] == 1
        assert pair.store.get(control_id)["revision"] == 0
        return

    pair = PaperPair(out, clock=lambda: settle)
    result = pair.advance(out / "execution", TRADE)
    assert result["candidate"]["already_current"] and result["control"]["committed"]
    assert all(row["already_current"] for row in pair.advance(out / "execution", TRADE).values())
    summaries = {}
    for arm, profile in pair.profiles.items():
        account = pair.store.get(profile["account_id"])
        (revision,) = pair.store.history(account["id"])
        fills = revision["fills"]
        assert account["revision"] == 1 and account["last_date"] == TRADE
        assert fills and all(row["timestamp"][:10] == TRADE for row in fills)
        assert all(row["signed_quantity"] > 0 and row["signed_quantity"].is_integer() for row in fills)
        cash = 10_000 - sum(row["execution_price"] * row["signed_quantity"] + row["fee"] for row in fills)
        assert abs(cash - account["account_state"]["cash"]) < 1e-8
        positions = {p["symbol"]: p["qty"] for p in account["account_state"]["positions"]}
        close_equity = cash
        for fill in fills:
            symbol = fill["symbol"]
            bar = pd.read_csv(out / "execution" / arm / "inputs" / f"{symbol}.csv", index_col=0).loc[TRADE]
            assert abs(fill["execution_price"] - bar.open * 1.001) < 1e-8
            assert abs(fill["fee"] - max(1, 0.003 * fill["execution_price"] * fill["signed_quantity"])) < 1e-8
            assert positions[symbol] == fill["signed_quantity"]
            close_equity += bar.close * positions[symbol]
        assert abs(revision["nav_series"][-1]["equity"] - close_equity) < 1e-8
        summaries[arm] = {
            "id": account["id"], "fills": len(fills), "cash": cash, "positions": positions, "equity": close_equity,
        }
    save(out / "rehearsal.json", {
        "archive_only": True, "first_real_forward_fill": False, "pre_open_seal_enforced": True,
        "open_reached_during_seal_rejected": True,
        "resealed_quote_rewrite_rejected": True,
        "process_restart_recovered_control": True, "repeat_did_not_duplicate_fills": True, "accounts": summaries,
    })


def second_month(out, phase):
    opening_distribution = (out / "opening_distribution_fixture.json").exists()
    if phase == "second-seal":
        pair = PaperPair(out, clock=lambda: datetime(2023, 5, 31, 22, tzinfo=timezone.utc))
        valuation = pair.advance(out / "second_valuation", SECOND_MONTH_END)
        assert all(row["committed"] and not row["result"]["fills"] for row in valuation.values())
        sealed = pair.seal(out / "second_decision", SECOND_MONTH_END)
        for arm, state in valuation.items():
            assert sealed["arms"][arm]["held"] == sorted(
                row["symbol"] for row in state["account"]["account_state"]["positions"]
            )
        return

    pair = PaperPair(out, clock=lambda: datetime(2023, 6, 6, 22, tzinfo=timezone.utc))
    result = pair.advance(out / "second_execution", SECOND_THROUGH)
    assert all(row["committed"] and row["account"]["revision"] == 3 for row in result.values())
    assert all(row["already_current"] for row in pair.advance(out / "second_execution", SECOND_THROUGH).values())
    summaries = {}
    for arm, row in result.items():
        account = row["account"]
        history = pair.store.history(account["id"])
        assert len(history) == 3
        positions = defaultdict(float)
        cash = 10_000.0
        fills, dividends = 0, 0
        for revision in history:
            for fill in revision["fills"]:
                date = fill["timestamp"][:10]
                qty = fill["signed_quantity"]
                symbol = fill["symbol"]
                quotes = pd.read_csv(out / "second_execution" / arm / "inputs" / f"{symbol}.csv", index_col=0)
                open_price = quotes.at[date, "open"]
                assert qty.is_integer()
                assert abs(fill["execution_price"] - open_price * (1.001 if qty > 0 else 0.999)) < 1e-8
                assert abs(fill["fee"] - max(1, 0.003 * fill["execution_price"] * abs(qty))) < 1e-8
                positions[symbol] += qty
                cash -= fill["execution_price"] * qty + fill["fee"]
                fills += 1
            for event in revision["corporate_actions"]:
                if event["kind"] == "dividend":
                    cash += event["held_size"] * event["amount"]
                    dividends += 1
                else:
                    assert opening_distribution and event["kind"] == "distribution" and event["child"] == FIXTURE_CHILD
                    positions[FIXTURE_CHILD] += event["held_size"] * event["ratio"]
        actual = account["account_state"]
        assert {symbol: qty for symbol, qty in positions.items() if qty} == {
            row["symbol"]: row["qty"] for row in actual["positions"]
        }
        assert abs(cash - actual["cash_including_claims"]) < 1e-8
        withheld = sum(
            claim["amount"] for claim in actual["cash_receivables"]
            if claim["date"] is None or SECOND_THROUGH <= claim["date"]
        )
        assert abs(cash - withheld - actual["cash"]) < 1e-8
        net_liquidation = cash
        for symbol, quantity in positions.items():
            if quantity:
                quote_path = out / "second_execution" / arm / "inputs" / f"{symbol}.csv"
                quotes = pd.read_csv(quote_path, index_col=0)
                net_liquidation += quantity * quotes.at[SECOND_THROUGH, "close"]
        assert abs(net_liquidation - row["result"]["nav_series"][-1]["equity"]) < 1e-8
        sales = sum(
            -fill["execution_price"] * fill["signed_quantity"] - fill["fee"]
            for fill in row["result"]["fills"] if fill["signed_quantity"] < 0
        )
        sales_claims = [claim for claim in actual["cash_receivables"] if claim["kind"] == "sale"]
        assert sales > 0 and abs(sales - sum(claim["amount"] for claim in sales_claims)) < 1e-8
        dates = {"2023-06-05", "2023-06-06"} if opening_distribution else {"2023-06-05"}
        assert {claim["date"] for claim in sales_claims} == dates
        (selection,) = row["result"]["rebalance_evidence"]
        assert selection["out_of_universe_holding_changes"] == ([FIXTURE_CHILD] if opening_distribution else [])
        if opening_distribution:
            assert FIXTURE_CHILD not in selection["targets"]
            assert any(
                fill["symbol"] == FIXTURE_CHILD and fill["reason"] == "modeled_delivered_share_sale"
                for fill in row["result"]["fills"]
            )
        for item in row["result"]["nav_series"]:
            day = item["date"]
            outstanding_sales = sum(
                claim["amount"] for claim in actual["cash_receivables"]
                if claim["kind"] == "sale"
                and (SECOND_TRADE if claim["symbol"] != FIXTURE_CHILD else "2023-06-02") <= day <= claim["date"]
            )
            assert item["cash_including_claims"] - item["cash"] + 1e-8 >= outstanding_sales
        summaries[arm] = {
            "fills": fills, "second_month_fills": len(row["result"]["fills"]), "dividends": dividends,
            "revision": account["revision"], "settled_cash": actual["cash"],
            "second_month_equity": net_liquidation, "sale_proceeds_on_hold_until_close": sales,
            "cash_receivables": actual["cash_receivables"],
            "opening_order_reconciliation": selection,
        }
    save(out / "two_month_rehearsal.json", {
        "archive_only": True, "accounts": summaries, "new_month_scores_preserve_committed_valuation": True,
        "resumed_and_repeated": True, "fictional_opening_distribution": opening_distribution,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("setup", "interrupt", "resume", "second-seal", "second-resume"))
    parser.add_argument("batch")
    parser.add_argument("--opening-distribution", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "agent"))
    out = HERE / "runtime" / args.batch
    if args.phase == "setup":
        setup(out, args.opening_distribution)
    elif args.phase.startswith("second-"):
        second_month(out, args.phase)
    else:
        run_phase(out, args.phase)


if __name__ == "__main__":
    main()
