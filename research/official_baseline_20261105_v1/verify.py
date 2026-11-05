"""Independent, standard-library audit of the official-engine baseline.

Reads immutable inputs, signed fills and exported daily NAV. Does not import
the official engine, research account calculator, signal adapter or pandas.
The only output is a new, non-overwritable comparison_review.json receipt.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, getcontext
import hashlib
import json
from pathlib import Path
import sqlite3

getcontext().prec = 40
D = Decimal
HERE = Path(__file__).resolve().parent
SYMBOLS = ("BTCUSDT", "ETHUSDT")
START, END = date(2025, 1, 1), date(2026, 10, 31)
FEE, SLIP, INITIAL = D("0.002"), D("0.0006"), D(1000)


def read(path):
    return json.loads(Path(path).read_text(), parse_float=D)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rows(path):
    with Path(path).open(newline="") as stream:
        return list(csv.DictReader(stream))


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def close(actual, expected, label, tolerance=D("0.0000001")):
    check(abs(D(str(actual)) - D(str(expected))) <= tolerance,
          f"{label}: {actual} != {expected}")


def daylist(start, end):
    return [(start + timedelta(days=i)).isoformat() for i in range((end-start).days+1)]


def summarize(values):
    peak, maximum = INITIAL, D(0)
    for value in values:
        peak = max(peak, value)
        maximum = max(maximum, 1-value/peak)
    return {"final_value": values[-1], "total_return": values[-1]/INITIAL-1,
            "max_close_drawdown_positive": maximum, "days": len(values)}


def verify(output):
    output = output.resolve()
    destination = output / "comparison_review.json"
    check(not destination.exists(), "Refusing to overwrite comparison_review.json")
    protocol = read(output / "protocol.json")
    execution = read(output / "execution.json")
    source = read(output / "source_receipt.json")
    check(len(execution["accounts"]) == 3, "Exactly three frozen accounts required")
    check({a["mode"] for a in execution["accounts"]} == {"trend", "matched_gross", "fixed80"}, "Unexpected candidates")
    check(protocol["capital"] == 1000 and protocol["window"] == [str(START), str(END)], "Window/capital changed")
    check(protocol["funding_rate"] == 0 and protocol["leverage"] == 1, "Proxy contract changed")
    check(not protocol["real_orders_enabled"], "Real orders must remain disabled")
    check(not execution["network_attempts_blocked"], "Unexpected network attempts during offline execution")
    frozen = {}

    def bind(path, expected=None):
        path = Path(path).resolve()
        digest = sha(path)
        if expected is not None:
            check(digest == expected, "SHA mismatch: " + str(path))
        frozen[str(path)] = digest

    for name in ("protocol.json", "execution.json", "source_receipt.json", "completion.json", "data-bridge.json"):
        bind(output / name)
    bind(output / "official-source.tar.gz", source["archive_sha256"])
    for relative, expected in source["files"].items():
        bind(output / "official_source" / relative, expected)
    for original, expected in protocol["inputs"].items():
        bind(original, expected)
    for relative, expected in protocol["copies"].items():
        bind(output / relative, expected)
    for relative, expected in protocol["local_code"].items():
        bind(output / "inputs" / relative, expected)
    bind(__file__)

    prices = {}
    full_days = daylist(date(2024, 12, 1), END)
    days = daylist(START, END)
    for symbol in SYMBOLS:
        data = rows(output / "inputs" / (symbol + ".csv"))
        check([r["date"] for r in data] == full_days, "Missing/duplicate source days: " + symbol)
        prices[symbol] = {r["date"]: {k: D(r[k]) for k in ("open", "high", "low", "close", "volume")} for r in data}
        for day, bar in prices[symbol].items():
            check(all(v.is_finite() and v > 0 for v in bar.values()), "Invalid source values")
            check(bar["low"] <= min(bar["open"], bar["close"]) <= max(bar["open"], bar["close"]) <= bar["high"], "Bad source OHLC")

    wednesdays = [(date.fromisoformat(d) + timedelta(days=2)).isoformat()
                  for d in days if date.fromisoformat(d).weekday() == 0
                  and date.fromisoformat(d) + timedelta(days=2) <= END]
    check(len(wednesdays) == 95, "Expected 95 in-window formations")
    hypotheses_path = output / "runtime/hypotheses.json"
    bind(hypotheses_path)
    hypotheses = {h["hypothesis_id"]: h for h in read(hypotheses_path)}
    database = output / "runtime/strategy_store.db"
    wal = Path(str(database) + "-wal")
    check(not wal.exists() or wal.stat().st_size == 0, "Database must be checkpointed before immutable read")
    bind(database)
    db = sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)
    db.row_factory = sqlite3.Row
    artifacts = {r["id"]: dict(r) for r in db.execute("SELECT * FROM artifacts")}
    benches = [dict(r) for r in db.execute("SELECT * FROM bench_history")]
    db.close()
    check(len(artifacts) == len(benches) == len(hypotheses) == 3, "Unexpected workflow record counts")
    reports, warnings = [], []
    for account in execution["accounts"]:
        mode = account["mode"]
        run = Path(account["run_dir"]).resolve()
        check(run.parent == output / "runtime/runs", "Run directory outside output")
        config, seal, card = (read(run / n) for n in ("config.json", "pre_execution_seal.json", "run_card.json"))
        for name in ("config.json", "pre_execution_seal.json", "run_card.json", "workflow_receipts.json"):
            bind(run / name)
        bind(run / "config.json", seal["config"])
        bind(run / "code/signal_engine.py", seal["signal"])
        check(card["reproducibility"]["config_hash"] == seal["config"] and card["reproducibility"]["strategy_hash"] == seal["signal"], "Run card does not match pre-execution seal")
        for artifact in card["artifacts"]:
            bind(run / artifact["path"], artifact["sha256"])
        check(config["rebalance_mask"] == wednesdays, "Execution dates differ")
        check(config["funding_rate"] == 0 and config["leverage"] == 1, "Noncash proxy configuration")
        close(config["slippage"], SLIP, "Slippage config")
        close(config["taker_rate"], FEE, "Fee config")
        check(config["evaluation_start_date"] == str(START) and config["end_date"] == str(END), "Evaluation dates differ")
        periods = card["annualisation"]["bars_per_year"]
        if periods != 365:
            warnings.append(f"{mode}: annualisation {periods} is unsuitable for daily 24/7 crypto; retained failed convention")

        nav = rows(run / "artifacts/equity.csv")
        targets = rows(run / "artifacts/target_positions.csv")
        check([r["timestamp"][:10] for r in nav] == days, "NAV calendar differs")
        check([r["timestamp"][:10] for r in targets] == days, "Target calendar differs")
        desired = dict.fromkeys(SYMBOLS, D(0))
        for day, target in zip(days, targets):
            if day in wednesdays:
                reference = date.fromisoformat(day) - timedelta(days=3)
                past = reference - timedelta(days=28)
                positive = {s: D("0.4") if prices[s][str(reference)]["close"] > prices[s][str(past)]["close"] else D(0) for s in SYMBOLS}
                desired = positive if mode == "trend" else dict.fromkeys(SYMBOLS, D("0.4") if mode == "fixed80" else sum(positive.values())/2)
            for symbol in SYMBOLS:
                close(target[symbol], desired[symbol], "Independent signal target " + day, D("1e-12"))

        fills_path = run / "artifacts/fills.jsonl"
        fills = [json.loads(line, parse_float=D) for line in fills_path.read_text().splitlines() if line.strip()]
        byday = defaultdict(list)
        for fill in fills:
            byday[fill["timestamp"][:10]].append(fill)
        check(set(byday).issubset(days), "Fill outside account calendar")
        cash, holdings = INITIAL, dict.fromkeys(SYMBOLS, D(0))
        min_cash, max_nav_error, total_fees = cash, D(0), D(0)
        terminal_count, reconstructed = 0, []
        for day, row in zip(days, nav):
            for fill in byday[day]:
                symbol, quantity = fill["symbol"], D(str(fill["signed_quantity"]))
                check(symbol in SYMBOLS and quantity != 0, "Invalid fill symbol/quantity")
                terminal = fill["reason"] == "end_of_backtest"
                if terminal:
                    check(day == str(END) and quantity < 0, "Invalid terminal liquidation")
                    terminal_count += 1
                else:
                    check(day in wednesdays, "Nonterminal fill outside frozen Wednesday: " + day)
                reference = prices[symbol][day]["close" if terminal else "open"]
                expected_price = reference * (1 + SLIP if quantity > 0 else 1 - SLIP)
                price, fee = D(str(fill["execution_price"])), D(str(fill["fee"]))
                close(price, expected_price, "Fill price", D("1e-8"))
                close(fee, abs(quantity)*price*FEE, "Fill fee", D("1e-9"))
                close(fill["notional"], abs(quantity)*price, "Fill notional")
                cash -= quantity * price + fee
                holdings[symbol] += quantity
                check(cash >= D("-1e-7"), "Borrowing detected in cash reconstruction")
                check(holdings[symbol] >= D("-1e-12"), "Short position detected")
                total_fees += fee
                min_cash = min(min_cash, cash)
            value = cash + sum(holdings[s]*prices[s][day]["close"] for s in SYMBOLS)
            max_nav_error = max(max_nav_error, abs(value-D(row["equity"])))
            close(value, row["equity"], "Reconstructed daily NAV " + day)
            reconstructed.append(value)
        check(all(abs(q) <= D("1e-12") for q in holdings.values()), "Official end positions not flat")
        calculated = summarize(reconstructed)
        metric = rows(run / "artifacts/metrics.csv")[0]
        close(metric["final_value"], calculated["final_value"], "Final NAV")
        close(metric["total_return"], calculated["total_return"], "Total return", D("1e-10"))
        close(metric["max_drawdown"], -calculated["max_close_drawdown_positive"], "Signed drawdown", D("1e-10"))
        annual = (float(calculated["final_value"]/INITIAL)**(periods/len(days)))-1
        close(metric["annual_return"], annual, "Annual return using recorded convention", D("1e-10"))
        for key in ("final_value", "total_return", "max_drawdown", "annual_return"):
            close(account["official_metrics"][key], metric[key], "Execution receipt metric " + key)

        aid, hid = account["artifact_id"], account["hypothesis_id"]
        check(artifacts[aid]["hypothesis_id"] == hid, "SDM hypothesis mismatch")
        check(Path(artifacts[aid]["signal_engine_path"]).resolve() == run / "code/signal_engine.py", "SDM signal mismatch")
        matching = [b for b in benches if b["artifact_id"] == aid and Path(b["run_dir"]).resolve() == run]
        check(len(matching) == 1 and matching[0]["bench_type"] == "initial", "Missing unique initial bench")
        check(matching[0]["test_start"] == str(START) and matching[0]["test_end"] == str(END), "Bench dates differ")
        for key in ("annual_return", "max_drawdown"):
            close(matching[0][key], metric[key], "SDM bench " + key)
        links = [r for r in hypotheses[hid]["run_cards"] if Path(r["backtest_run_dir"]).resolve() == run]
        check(len(links) == 1, "Missing unique hypothesis-to-run link")
        for key in ("final_value", "total_return", "annual_return", "max_drawdown"):
            close(links[0]["metrics"][key], metric[key], "Hypothesis linked metric " + key)

        old_name = protocol["candidates"][mode]
        old = read(output / "inputs" / (old_name + "_summary.json"))
        old_source = next(Path(p) for p in protocol["inputs"] if Path(p).name == "summary.json" and Path(p).parent.name == old_name)
        old_curve_path = old_source.parent / "daily_curve.json"
        bind(old_curve_path)
        old_curve = read(old_curve_path)
        check([r["date"] for r in old_curve] == days, "Old model daily grid differs")
        old_values = {"nav": summarize([D(r["nav"]) for r in old_curve]),
                      "nav_less_exit_fees": summarize([D(r["nav_less_exit_fees"]) for r in old_curve])}
        for field, summary_key in (("nav", old["nav_metrics"]), ("nav_less_exit_fees", old["windows"]["all"])):
            close(old_values[field]["final_value"], summary_key["end_nav"], "Old independently summarized NAV")
            close(old_values[field]["total_return"], summary_key["net_return"], "Old independently summarized return")
            close(old_values[field]["max_close_drawdown_positive"], summary_key["max_close_drawdown"], "Old independently summarized drawdown")
        check(account["same_account_contract"] is False, "Must not claim old ledger equivalence")
        reports.append({"mode": mode, "run_dir": str(run), "run_card": str(run / "run_card.json"),
            "artifact_id": aid, "hypothesis_id": hid, "status": "PASS_ACCOUNT_RECONSTRUCTION",
            "daily_nav": calculated, "filled_records": len(fills), "terminal_fill_count": terminal_count,
            "total_fees": total_fees, "minimum_cash": min_cash, "maximum_daily_nav_error": max_nav_error,
            "end_cash": cash, "end_positions": holdings, "annualisation_bars_per_year": periods,
            "annualisation_accepted": periods == 365, "independent_annual_return": annual,
            "old_model_daily_summaries": old_values, "old_reported_fill_count": old["fills"],
            "return_difference_vs_old_fee_reserve": calculated["total_return"]-old_values["nav_less_exit_fees"]["total_return"],
            "same_account_contract": False, "workflow_links_verified": True})

    for path, expected in frozen.items():
        check(sha(path) == expected, "Source changed during review: " + path)
    accepted = not warnings
    review = {"status": "PASS_OFFICIAL_BASELINE_COMPARISON" if accepted else "REJECT_ANNUALISATION_CONVENTION",
        "reviewed_at_utc": datetime.now(timezone.utc).isoformat(), "method": "Independent Decimal cash and holdings from signed fills; close marking from input CSV; no account calculator imports",
        "account_count": len(reports), "verified_daily_nav_rows": sum(r["daily_nav"]["days"] for r in reports),
        "verified_fills": sum(r["filled_records"] for r in reports), "verified_scheduled_execution_dates_per_account": 95,
        "official_source_files_hash_verified": len(source["files"]), "accounts": reports, "warnings": warnings,
        "frozen_sources": frozen, "source_read_only": True, "same_account_contract": False,
        "limitations": protocol["limitations"], "independent_oos_verified": False, "orders_enabled": False,
        "economic_promotion": False, "production_eligible": False,
        "cash_equivalence_scope": "Only this realized long-only 1x zero-funding fill path; no spot execution, liquidity or general futures equivalence claim",
        "old_comparison_scope": "Old daily NAV and fee-reserve metrics independently summarized; old fills not re-audited in this review",
        "terminal_convention": "Official recorded liquidation sells at final close with adverse slippage and fees; old retains holdings plus fee-only reserve"}
    with destination.open("x") as stream:
        json.dump(review, stream, indent=2, default=str, allow_nan=False)
        stream.write("\n")
    print(json.dumps({k: review[k] for k in ("status", "account_count", "verified_daily_nav_rows", "verified_fills", "warnings")}, indent=2))
    return accepted


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "results_v2")
    args = parser.parse_args()
    raise SystemExit(0 if verify(args.output) else 2)
