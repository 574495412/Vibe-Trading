"""Reconcile actual native ledgers; this is not another account simulator."""
from pathlib import Path
import json
import math
import sqlite3

import pandas as pd

from common import HERE, read, save, sha


def close(a, b):
    assert math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-8), (a, b)


def main():
    root = HERE / "runtime/accounts_v1"
    accounts = read(root / "accounts.json")
    assert len(accounts) == 24
    manifest = read(root / "batch_manifest.json")
    for path, digest in manifest["source_hashes"].items():
        assert sha(path) == digest, path
    db = sqlite3.connect(f"file:{root / 'strategy_store.db'}?mode=ro", uri=True)
    assert db.execute("pragma integrity_check").fetchone() == ("ok",)
    assert db.execute("select count(*) from artifacts").fetchone() == (24,)
    assert db.execute("select count(*) from bench_history").fetchone() == (24,)
    assert db.execute("select count(*) from artifacts where status='disabled'").fetchone() == (24,)
    results, financial = [], {}
    financial_names = ["equity.csv", "positions.csv", "target_positions.csv", "fills.jsonl",
                       "cash_account_journal.json", "cash_receivables.json", "metrics.csv",
                       "trades.csv", "campaigns.json"]
    for account in accounts:
        assert account["status"] == "ok" and account["bench_record"]["status"] == "recorded"
        run = Path(account["run_dir"])
        assert read(run / "state.json")["status"] == "success"
        bench = db.execute("select run_dir,bench_type from bench_history where artifact_id=?",
                           (account["artifact_id"],)).fetchall()
        assert bench == [(str(run), "initial")]
        assert len(read(run / "bench_readback.json")) == 1
        cfg = read(run / "config.json")
        event, = cfg["us_corporate_actions"]
        out = run / "artifacts"
        fills = [json.loads(line) for line in (out / "fills.jsonl").read_text().splitlines()]
        assert len(fills) == 2
        entry, exit = fills
        q = entry["signed_quantity"]
        assert q > 0 and q == int(q) and exit["signed_quantity"] == -q
        assert entry["symbol"] == event["symbol"] and exit["symbol"] == event["child"]
        assert entry["action"] == "open" and exit["action"] == "close"
        assert exit["reason"] == "modeled_delivered_share_sale"
        assert entry["timestamp"][:10] <= event["last_trade_date"] < event["date"] < exit["timestamp"][:10]
        sessions = cfg["us_settlement_dates"]
        assert exit["timestamp"][:10] == next(d for d in sessions if d > event["date"])
        frames = {s: pd.read_csv(out / f"ohlcv_{s}.csv", index_col=0) for s in cfg["codes"]}
        for fill, sign in ((entry, 1), (exit, -1)):
            day = fill["timestamp"][:10]
            op = frames[fill["symbol"]].loc[day, "open"]
            close(fill["execution_price"], op * (1 + sign * cfg["slippage_us"]))
            close(fill["notional"], q * fill["execution_price"])
            close(fill["fee"], max(cfg["us_minimum_fee"], fill["notional"] * cfg["us_commission"]))
        before_sale = cfg["initial_cash"] - entry["notional"] - entry["fee"]
        proceeds = exit["notional"] - exit["fee"]
        final_cash = before_sale + proceeds
        receivable, = read(out / "cash_receivables.json")
        future = [s for s in sessions if s > exit["timestamp"][:10]]
        settlement = future[1]  # These frozen 2022 cases use T+2.
        first_available = next(s for s in sessions if s > settlement)
        assert receivable["date"] == settlement and receivable["symbol"] == event["child"]
        assert receivable["kind"] == "sale"
        close(receivable["amount"], proceeds)
        equity = pd.read_csv(out / "equity.csv", index_col=0)
        positions = pd.read_csv(out / "positions.csv", index_col=0)
        journal = {r["date"]: r for r in read(out / "cash_account_journal.json")}
        for day, row in equity.iterrows():
            if day < event["date"]:
                symbol, capital = event["symbol"], before_sale
            elif day < exit["timestamp"][:10]:
                symbol, capital = event["child"], before_sale
            else:
                symbol, capital = None, final_cash
            holding_value = q * frames[symbol].loc[day, "close"] if symbol else 0.
            close(row["equity"], capital + holding_value)
            for code in cfg["codes"]:
                close(positions.loc[day, code], holding_value / row["equity"] if code == symbol else 0.)
            cash = journal[day]
            close(cash["capital_including_claims"], capital)
            available = final_cash if day >= first_available else before_sale
            close(cash["available_cash"], available)
            close(cash["unavailable_claims"], capital - available)
        close(equity.iloc[-1]["equity"], final_cash)
        entitlement_path = out / "stock_successor_entitlements.json"
        if account["mode"] == "source_checked":
            entitlement, = read(entitlement_path)
            assert entitlement["parent_quantity"] == entitlement["whole_child_quantity"] == q
            assert entitlement["cash_created"] == entitlement["fractional_shares_created"] == 0
            assert entitlement["processing_date"] == event["date"]
            assert entitlement["broker_delivery_certified"] is False
        else:
            assert not entitlement_path.exists()
        metrics = pd.read_csv(out / "metrics.csv").iloc[0]
        # Preserve the existing campaign classifier's cross-symbol limitation.
        assert metrics["campaign_evidence_complete"] == 0
        financial[account["key"]] = {n: sha(out / n) for n in financial_names}
        results.append(dict(key=account["key"], artifact_id=account["artifact_id"], run_dir=str(run),
            delivered_whole_shares=int(q), native_final_nav=float(equity.iloc[-1]["equity"]),
            entry_fee=entry["fee"], exit_fee=exit["fee"], modeled_settlement_date=settlement,
            modeled_buying_power_first_available=first_available,
            campaign_metrics_complete=False, financial_hashes=financial[account["key"]]))
    pairs = []
    for parent in ("HFC", "DISCA", "DISCK"):
        for cost in ("standard", "stress"):
            for claim in ("gross", "zero"):
                left, right = (f"{parent}_{mode}_{cost}_{claim}" for mode in ("legacy", "source_checked"))
                assert financial[left] == financial[right], (left, right)
                pairs.append(dict(legacy=left, source_checked=right, financial_files_byte_equal=financial_names))
            # There are no cash claims in these 1:1 events; these are controls, not independent trials.
            for mode in ("legacy", "source_checked"):
                assert financial[f"{parent}_{mode}_{cost}_gross"] == financial[f"{parent}_{mode}_{cost}_zero"]
    db.close()
    save(HERE / "native_audit.json", dict(actual_native_accounts=24, actual_unique_initial_benches=24,
        disabled_artifacts=24, sourced_entitlements=12, legacy_financial_parity_pairs=pairs,
        all_fill_price_fee_quantity_and_daily_nav_reconciliations_pass=True, accounts=results,
        settlement_contract="Historical T+2 settlement date; buying power only on the following session (conservative native close-time availability assumption)",
        calendar_or_settlement_contract_changed=False, campaign_alias_classifier_complete=False,
        campaign_win_rate_and_profit_factor_admitted=False,
        source_clock_is_modeled_not_historical_feed_certification=True,
        short_window_annualized_metrics_admitted=False, alpha_evidence=False, production_eligible=False))
    print("AUDITED 24 native accounts, 24 benches, 12 byte-equal financial pairs; daily NAV and cash reconciled")


if __name__ == "__main__":
    main()
