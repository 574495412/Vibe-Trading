"""Audit the committed isolated native SQLite ledger without advancing either account."""

import argparse
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sqlite3
import sys

import pandas as pd

from forward_calendar import verify_sealing_window
from forward_paper import PaperPair, check_files, input_prefix
from paper_next_open import digest
from run_native import ROOT, read, save
from signal_engine import N_DROP, TOP_K
from stage_filing_paper import OUT


def check(condition, message):
    if not condition:
        raise ValueError(message)


def close_enough(actual, expected, field):
    check(math.isclose(actual, expected, rel_tol=0, abs_tol=1e-7), f"{field}: expected {expected}, found {actual}")


def group_by_day(rows, key):
    days = defaultdict(list)
    for row in rows:
        days[row[key][:10]].append(row)
    return days


def read_accounts(pair):
    with closing(sqlite3.connect(pair.db.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        result = {}
        for arm, profile in pair.profiles.items():
            account_id = profile["account_id"]
            row = db.execute("SELECT document FROM accounts WHERE id = ?", (account_id,)).fetchone()
            check(row is not None, f"{arm} account is missing")
            revisions = db.execute(
                "SELECT revision, document FROM steps WHERE account_id = ? ORDER BY revision", (account_id,)
            ).fetchall()
            account = json.loads(row[0])
            check([i for i, _ in revisions] == list(range(1, account["revision"] + 1)), f"{arm} revisions are incomplete")
            result[arm] = account, [json.loads(record) for _, record in revisions]
        return result


def sealed_decisions(pair, session, binding):
    windows = {day: window for day, window in pair.windows.items() if window["execution_session"] <= session}
    check(set(windows) == binding["decision_sha256"].keys(), "execution receipt is missing a sealed decision")
    decisions = {}
    for day, window in windows.items():
        path = pair.root / "decisions" / f"{day}.json"
        check_files({str(path): binding["decision_sha256"][day]})
        sealed = read(path)
        check(sealed["window"] == window, "decision timing changed")
        verify_sealing_window(window, sealed["sealed_at_utc"], sealed["capture_times"])
        decisions[window["execution_session"]] = (day, sealed)
    return decisions


def independent_arithmetic(step, account, history, session, expected_sessions, seals, arm):
    """Reconcile recorded fills and entitlements. This never decides or matches an order."""
    initial = account["initial_state"]
    state = account["account_state"]
    config = step.config
    initial_cash = float(config["initial_cash"])
    check(initial == {"cash": initial_cash, "positions": []}, "forward account did not begin flat")
    cash = initial_cash
    holdings = defaultdict(float)
    claims = []
    nav = [item for record in history for item in record["nav_series"]]
    check([row["date"] for row in nav] == expected_sessions, "account has missing or duplicate valuation days")
    all_fills = [fill for record in history for fill in record["fills"]]
    fills = group_by_day(all_fills, "timestamp")
    actions = group_by_day([row for record in history for row in record["corporate_actions"]], "processed_session")
    target_records = [row for record in history for row in record["rebalance_evidence"]]
    check([row["date"] for row in target_records] == list(seals), "recorded rebalances do not match sealed sessions")
    recorded_targets = {row["date"]: row for row in target_records}
    quotes, _ = step.market_data(pd.Timestamp(session))
    settlement_days = config["us_settlement_dates"]

    def settle(day):
        lag = 1 if day >= "2024-05-28" else 2
        after = [value for value in settlement_days if value > day]
        check(len(after) >= lag, f"settlement calendar runs out after {day}")
        return after[lag - 1]

    def claim(symbol, amount, pay_date, kind):
        claims.append({"symbol": symbol, "amount": amount, "date": pay_date, "kind": kind})

    for row in nav:
        day = row["date"]
        ts = pd.Timestamp(day)
        for event in actions[day]:
            symbol, kind = event["symbol"], event["kind"]
            close_enough(holdings[symbol], event["held_size"], f"{day} {symbol} entitlement quantity")
            amount = float(event.get("amount", 0))
            if kind in {"distribution", "merger"} and event.get("child"):
                holdings[event["child"]] += holdings[symbol] * float(event["ratio"])
            if kind == "split":
                holdings[symbol] *= float(event["ratio"])
                fractional = float(event.get("fractional_size", 0))
                if fractional:
                    opening = float(quotes[symbol].at[ts, "open"]) * (1 - config["slippage_us"])
                    fee = max(config["us_minimum_fee"], config["us_commission"] * fractional * opening)
                    close_enough(event["modeled_fractional_price"], opening, f"{day} fractional opening price")
                    close_enough(event["modeled_fractional_fee"], fee, f"{day} fractional commission")
                    proceeds = fractional * opening - fee
                    cash += proceeds
                    claim(symbol, proceeds, settle(day), "modeled_fractional_cash")
                    holdings[symbol] -= fractional
            else:
                check(kind in {"distribution", "merger", "dividend"}, f"unverified corporate action {kind}")
                if amount:
                    pay = event.get("pay_date")
                    gross = holdings[symbol] * amount if pay or config["us_unknown_cash_claim_value"] == "gross" else 0
                    cash += gross
                    claim(symbol, gross, pay, kind)
                if kind == "merger":
                    holdings[symbol] = 0
        # Forced liquidation of delivered shares is processed by the native engine before rebalancing.
        forced = [fill for fill in fills[day] if fill["reason"] == "modeled_delivered_share_sale"]
        before_orders = dict(holdings)
        for fill in forced:
            before_orders[fill["symbol"]] += fill["signed_quantity"]
        if day in seals:
            sealed = seals[day][1]["arms"][arm]
            recorded = recorded_targets[day]
            check(sealed["account_id"] == account["id"], "sealed target belongs to another account")
            check(recorded["targets"] == sealed["targets"] and recorded["sealed_holdings"] == sealed["held"],
                  "native order target differs from pre-open seal")
            check(recorded["holdings_at_open"] == sorted(s for s, qty in before_orders.items() if qty > 1e-9),
                  "recorded pre-order holdings do not reconcile")
            universe = set(sealed["ranked"])
            check(universe.intersection(recorded["holdings_at_open"]) == universe.intersection(sealed["held"]),
                  "eligible holdings changed between the seal and the open")
            targets = sealed["targets"]
            check(len(targets) == TOP_K and targets.keys() <= universe and set(targets.values()) == {1 / TOP_K},
                  "sealed targets violate the equal-weight top-ten contract")
            incumbents = [symbol for symbol in sealed["ranked"] if symbol in recorded["holdings_at_open"]][:TOP_K]
            check(len(set(incumbents) - targets.keys()) <= N_DROP, "sealed target exceeded the elective replacement limit")
        for fill in fills[day]:
            symbol, quantity = fill["symbol"], float(fill["signed_quantity"])
            check(quantity != 0, "zero-quantity fill")
            check(day in seals or fill in forced, "strategy fill has no pre-open seal")
            if fill not in forced:
                check(quantity.is_integer(), "normal order is not whole-share")
            if quantity > 0:
                check(symbol in seals[day][1]["arms"][arm]["targets"], "buy is outside sealed targets")
            raw_open = float(quotes[symbol].at[ts, "open"])
            opening = raw_open * (1 + math.copysign(config["slippage_us"], quantity))
            fee = max(config["us_minimum_fee"], config["us_commission"] * abs(quantity) * opening)
            close_enough(fill["execution_price"], opening, f"{day} {symbol} execution price")
            close_enough(fill["fee"], fee, f"{day} {symbol} fee")
            close_enough(fill["notional"], abs(quantity) * opening, f"{day} {symbol} notional")
            cash -= quantity * opening + fee
            if quantity < 0:
                claim(symbol, -quantity * opening - fee, settle(day), "sale")
            holdings[symbol] += quantity
            check(holdings[symbol] >= -1e-8, "sale exceeded available shares")
            available = cash - sum(c["amount"] for c in claims if c["date"] is None or day <= c["date"])
            check(available >= -1e-7, "fill spent unsettled or unavailable cash")
        available = cash - sum(c["amount"] for c in claims if c["date"] is None or day <= c["date"])
        equity = cash + sum(float(quotes[s].at[ts, "close"]) * qty for s, qty in holdings.items() if qty > 1e-9)
        close_enough(row["cash"], available, f"{day} settled cash")
        close_enough(row["cash_including_claims"], cash, f"{day} capital")
        close_enough(row["equity"], equity, f"{day} NAV")
    positions = {p["symbol"]: p["qty"] for p in state["positions"]}
    check({symbol for symbol, qty in holdings.items() if qty > 1e-9} == positions.keys(), "persisted symbols do not reconcile")
    for symbol, quantity in positions.items():
        close_enough(quantity, holdings[symbol], f"persisted {symbol} quantity")
    recorded_claims = state["cash_receivables"]
    check(len(claims) == len(recorded_claims), "persisted claim count differs")
    for observed, expected in zip(recorded_claims, claims, strict=True):
        check(all(observed[key] == expected[key] for key in ("symbol", "kind", "date")), "persisted claim terms differ")
        close_enough(observed["amount"], expected["amount"], "persisted claim amount")
    close_enough(state["cash"], nav[-1]["cash"], "persisted settled cash")
    close_enough(state["cash_including_claims"], nav[-1]["cash_including_claims"], "persisted capital")
    return {
        "account_id": account["id"], "revision": account["revision"], "valuation_days": len(nav),
        "rebalance_sessions": list(seals), "fills": len(all_fills),
        "first_session_fills": len(fills[next(iter(seals))]) if seals else 0,
        "ending_cash": state["cash"], "ending_equity": nav[-1]["equity"],
        "holdings": len(state["positions"]), "cash_claims": len(claims), "ledger_records_sha256": digest(history),
    }


def observation_summary(schedule, windows, seals, records, through, is_forward):
    first = min(window["execution_session"] for window in windows.values())
    last = schedule.index[-1].date().isoformat()
    complete_months = 0
    for execution in seals:
        month_end = pd.Timestamp(execution) + pd.offsets.MonthEnd(0)
        close_date = schedule.loc[execution:month_end].index[-1].date().isoformat()
        complete_months += close_date <= through
    ready = (
        is_forward
        and complete_months >= 12
        and len(seals) == len(windows)
        and through == last
        and all(
            any(fill["timestamp"][:10] == first for record in history for fill in record["fills"])
            for _, history in records.values()
        )
    )
    result = {
        "first_execution_session": first, "last_observation_session": last,
        "complete_observation_months": complete_months, "minimum_months": 12,
        "paired_forward_performance_ready": ready,
    }
    if ready:
        metrics = {}
        for arm, (account, history) in records.items():
            initial = account["initial_state"]["cash"]
            nav = [row for record in history for row in record["nav_series"] if first <= row["date"] <= last]
            check(nav[0]["date"] == first and nav[-1]["date"] == last, "forward NAV window is incomplete")
            equity = pd.Series([initial, *(row["equity"] for row in nav)])
            fills = [fill for record in history for fill in record["fills"] if first <= fill["timestamp"][:10] <= last]
            metrics[arm] = {
                "net_return": float(equity.iloc[-1] / initial - 1),
                "max_daily_close_drawdown": float((1 - equity / equity.cummax()).max()),
                "fill_count": len(fills),
                "fees": sum(fill["fee"] for fill in fills),
                "gross_traded_notional": sum(fill["notional"] for fill in fills),
                "end_settled_cash": nav[-1]["cash"],
                "end_cash_including_claims": nav[-1]["cash_including_claims"],
            }
        result["metrics"] = metrics
        result["candidate_minus_control"] = {
            field: value - metrics["control"][field] for field, value in metrics["candidate"].items()
        }
    return result


def audit(pair, bundle, session):
    steps, _, bundle_sha = pair.load(bundle, "execution", session)
    binding = read(pair.root / "execution" / f"{session}.json")
    check(binding["bundle_sha256"] == bundle_sha, "audit bundle differs from the committed execution")
    seals = sealed_decisions(pair, session, binding)
    expected_days = pair.schedule.loc[pair.start:session].index.strftime("%Y-%m-%d").tolist()
    results = {}
    accounts = read_accounts(pair)
    for arm, (account, history) in accounts.items():
        check(bool(history) and account["last_date"] == session, f"{arm} ledger is not committed through {session}")
        check(all(record["account_id"] == account["id"] for record in history), "step belongs to a different account")
        dates = [record["data_as_of"] for record in history]
        check(dates == sorted(set(dates)) and dates[-1] == session, "revision dates are inconsistent")
        check(account["last_result"] == history[-1] and account["account_state"] == history[-1]["end_state"],
              f"{arm} account and native history disagree")
        step = steps[arm]
        check(binding["market_prefix_sha256"][arm] == input_prefix(step, session, include_signal=False),
              f"{arm} market inputs differ from committed receipt")
        for day, sealed in seals.values():
            check(input_prefix(step, day) == sealed["input_prefix_sha256"][arm],
                  f"{arm} signal inputs differ from the pre-open seal")
        results[arm] = independent_arithmetic(step, account, history, session, expected_days, seals, arm)
    is_forward = pair.root == OUT
    return {
        "audited_at_utc": datetime.now(timezone.utc).isoformat(), "through": session, "scope": (
            "isolated_forward_paper" if is_forward else "historical_rehearsal"
        ),
        "first_forward_fills_reconciled": is_forward and all(row["first_session_fills"] > 0 for row in results.values()),
        "paired_observation": observation_summary(pair.schedule, pair.windows, seals, accounts, session, is_forward),
        "execution_bundle_sha256": bundle_sha, "accounts": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--ledger-root", type=Path, default=OUT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "agent"))
    if args.output.exists():
        raise FileExistsError(args.output)
    report = audit(PaperPair(args.ledger_root, read_only=True), args.bundle, args.session)
    save(args.output, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
