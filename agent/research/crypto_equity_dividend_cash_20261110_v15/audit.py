"""Read-only event/source and native-account audit; no account simulation."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re

from bs4 import BeautifulSoup
import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
URL = "https://www.hsbc.com/investors/shareholder-and-dividend-information/dividend-information-and-timetable"


def read(path):
    return json.loads(Path(path).read_text())


def save(name, data):
    (HERE / name).write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def iso(value):
    return str(pd.Timestamp(value).date())


def hsbc_records():
    soup = BeautifulSoup((HERE / "sources/hsbc_dividend_history.html").read_bytes(), "html.parser")
    records = []
    for table in soup.find_all("table"):
        headings = table.find_all("th")
        if not headings or headings[0].get_text(strip=True) != "Dividend":
            continue
        for tr in table.select("tbody > tr"):
            cells = tr.find_all("td", recursive=False)
            if len(cells) < 5 or not cells[1].get_text(strip=True):
                continue
            dates = []
            for item in tr.select("li"):
                dates.append((iso(item.select_one(".timetable__date").get_text(" ", strip=True)),
                              item.select_one(".timetable__info").get_text(" ", strip=True)))
            ex = [d for d, label in dates if "ex-dividend" in label and "Hong Kong" in label]
            fx = [d for d, label in dates if "Exchange rate determined" in label]
            amount = cells[3].get_text(" ", strip=True)
            usd = re.search(r"US\$([0-9.]+)", amount)
            hkd = re.search(r"HK\$([0-9.]+)", amount)
            assert len(ex) <= 1 and len(fx) <= 1
            records.append({"symbol": "0005.HK", "label": cells[0].get_text(" ", strip=True),
                            "announcement_date": iso(cells[1].get_text(" ", strip=True)),
                            "pay_date": iso(cells[2].get_text(" ", strip=True)),
                            "ex_date_hk": ex[0] if ex else None,
                            "declared_currency": "USD", "declared_amount": float(usd[1]),
                            "final_hkd_amount": float(hkd[1]) if hkd else None,
                            "fx_determination_date": fx[0] if fx else None,
                            "source": URL})
    # The archive omits the FX timetable for the 2020 interim (paid in 2021).
    # Separate dated issuer notice proves this final conversion was determined later.
    row = next(r for r in records if r["ex_date_hk"] == "2021-03-11")
    row.update(fx_determination_date="2021-04-19", fx_notice="sources/hsbc_20210419_fx.pdf")
    assert len({r["ex_date_hk"] for r in records if r["ex_date_hk"]}) == sum(r["ex_date_hk"] is not None for r in records)
    return records


def aia_records():
    soup = BeautifulSoup((HERE / "sources/aia.html").read_bytes(), "html.parser")
    periods = defaultdict(dict)
    for node in soup.select(".cmp-flexbox, .cmp-layoutcomponent__row"):
        text = node.get_text(" ", strip=True)
        m = re.fullmatch(r"(\d{1,2} [A-Za-z]+ \d{4}) (\d{4} (?:Final|Interim)) Dividend (Payment Date|Ex-dividend Date|Record Date)", text)
        if m:
            field = {"Payment Date": "pay_date", "Ex-dividend Date": "ex_date_hk", "Record Date": "record_date"}[m[3]]
            date = iso(m[1])
            assert field not in periods[m[2]] or periods[m[2]][field] == date
            periods[m[2]][field] = date
    return [{"symbol": "1299.HK", "period": period, **fields,
             "source": "https://www.aia.com/en/investor-relations/overview/financial-calendar",
             "admission": "DATE_RECONCILIATION_ONLY; amount/currency/declaration notice not admitted"}
            for period, fields in periods.items()]


def hkex_records():
    soup = BeautifulSoup((HERE / "sources/hkex.html").read_bytes(), "html.parser")
    out = []
    for tr in soup.select("table tbody tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all("td", recursive=False)]
        if not cells or not re.fullmatch(r"20\d\d", cells[0]):
            continue
        for label, offset in [("interim", 3), ("final_or_second_interim", 5)]:
            if len(cells) <= offset + 1:
                continue
            m = re.fullmatch(r"([0-9.]+)\s*\^?", cells[offset])
            if m:
                out.append({"symbol": "0388.HK", "fiscal_year": int(cells[0]), "label": label,
                            "currency": "HKD", "amount": float(m[1]), "pay_date": iso(cells[offset+1]),
                            "source": "https://www.hkexgroup.com/Investor-Relations/Shareholder-Information/Dividend/Dividend-History?sc_lang=en",
                            "admission": "PAYMENT_AND_AMOUNT_CANDIDATE_ONLY; exdate/announcement not on this table"})
    return out


def main():
    parents = read(HERE.parent / "crypto_equity_rank_buffer_20261110_v14/results.json")["accounts"]
    base = next(r for r in parents if r["key"] == "HK_full_off_standard_gross")
    cfg_path = Path(base["run_dir"]) / "config.json"
    cfg = read(cfg_path)
    actions = cfg["hk_corporate_actions"]
    dividends = [dict(e) for e in actions if e["kind"] == "dividend"]
    keys = [(e["symbol"], e["date"], e["kind"]) for e in actions]
    assert len(keys) == len(set(keys))
    assert all(math.isfinite(e["amount"]) and e["amount"] > 0 for e in dividends)
    assert len(dividends) == 176
    records = hsbc_records()
    aia = aia_records()
    hkex = hkex_records()
    matched = {r["ex_date_hk"]: r for r in records if r["ex_date_hk"]}
    comparisons = []
    for event in dividends:
        event.update(event_id=f"{event['symbol']}:{event['date']}:dividend",
                     declared_currency=None, amount_known_date=None,
                     timing_admission="UNRESOLVED_NO_PRIMARY_TIMETABLE")
        if event["symbol"] != "0005.HK":
            continue
        source = matched.get(event["date"])
        if source is None:
            comparisons.append({"event_id": event["event_id"], "status": "UNRESOLVED_NO_EXDATE_ON_PRIMARY_ARCHIVE"})
            continue
        assert source["announcement_date"] <= event["date"] < source["pay_date"]
        delta = event["amount"] - source["final_hkd_amount"]
        assert abs(delta) < 1e-9
        fx_date = source["fx_determination_date"]
        late = bool(fx_date and fx_date > event["date"])
        event.update(declared_currency="USD", declared_amount=source["declared_amount"],
                     issuer_pay_date=source["pay_date"], announcement_date=source["announcement_date"],
                     amount_known_date=fx_date,
                     timing_admission="REJECT_EXDATE_FINAL_FX" if late else "UNRESOLVED_FX_NOTICE_DATE",
                     primary_source=source["source"])
        comparisons.append({"event_id": event["event_id"], "status": "EXDATE_AND_FINAL_AMOUNT_MATCH",
                            "amount_difference": delta, "pay_date": source["pay_date"],
                            "fx_determination_date": fx_date, "final_fx_known_after_exdate": late,
                            "fx_calendar_days_after_exdate": (pd.Timestamp(fx_date) - pd.Timestamp(event["date"])).days if fx_date else None})
    events_by_key = {(e["symbol"], e["date"]): e for e in dividends}
    bridge_path = Path(base["run_dir"]) / "data_bridge.yaml"
    bridge = yaml.safe_load(bridge_path.read_text())
    feature_path = Path(next(s["path"] for s in bridge["sources"] if s["symbol"] == "0005.HK"))
    features = pd.read_csv(feature_path, index_col=0, parse_dates=True)
    feature_audit = []
    for event in dividends:
        if event["symbol"] != "0005.HK":
            continue
        date = pd.Timestamp(event["date"])
        if date not in features.index or features.index.get_loc(date) == 0:
            continue
        i = features.index.get_loc(date)
        current, previous = features.iloc[i], features.iloc[i-1]
        implied_cash = current.total_return / previous.total_return * previous.close - current.close
        error = implied_cash - event["amount"]
        assert abs(error) < 1e-8
        feature_audit.append({"event_id": event["event_id"], "observed_tri_implied_cash": float(implied_cash),
                              "old_final_hkd_amount": event["amount"], "reconciliation_error": float(error),
                              "late_final_fx": event["timing_admission"] == "REJECT_EXDATE_FINAL_FX"})
    date_candidates = []
    for event in dividends:
        if event["symbol"] == "1299.HK":
            matches = [r for r in aia if r.get("ex_date_hk") == event["date"] and "pay_date" in r]
            assert len(matches) <= 1
            date_candidates.append({"event_id": event["event_id"], "status": "EXDATE_AND_PAYDATE_MATCH" if matches else "UNRESOLVED_PRIMARY_CALENDAR", "candidates": matches})
        elif event["symbol"] == "0388.HK":
            # This is a source discovery join, NOT sufficient event identity evidence.
            matches = [r for r in hkex if abs(r["amount"] - event["amount"]) < 1e-9 and
                       0 < (pd.Timestamp(r["pay_date"]) - pd.Timestamp(event["date"])).days <= 120]
            date_candidates.append({"event_id": event["event_id"], "status": "PAYDATE_AMOUNT_CANDIDATE_NOT_ADMITTED" if len(matches) == 1 else "UNRESOLVED_PRIMARY_TABLE", "candidates": matches})
    accounts, detail, receipts = [], [], {str(feature_path): sha(feature_path), str(bridge_path): sha(bridge_path)}
    for row in parents:
        if row["cost"] != "standard" or row["claim"] != "gross":
            continue
        run = Path(row["run_dir"])
        paths = [run / "config.json", run / "artifacts/corporate_action_journal.json",
                 run / "artifacts/cash_receivables.json", run / "artifacts/cash_account_journal.json",
                 run / "artifacts/equity.csv"]
        for path in paths:
            receipts[str(path)] = sha(path)
        assert read(paths[0])["hk_corporate_actions"] == actions
        journal = read(paths[1])
        accrued = defaultdict(float)
        late_amount, late_count, hsbc_count = 0.0, 0, 0
        for event in journal:
            if event["kind"] != "dividend":
                continue
            quantity = event.get("dividend_entitled_size", event["held_size"])
            value = quantity * event["amount"]
            source = events_by_key[(event["symbol"], event["date"])]
            late = source["timing_admission"] == "REJECT_EXDATE_FINAL_FX"
            accrued[event["symbol"]] += value
            late_amount += value if late else 0
            late_count += int(late and quantity > 0)
            hsbc_count += int(event["symbol"] == "0005.HK" and quantity > 0)
            detail.append({"key": row["key"], "event_id": source["event_id"],
                           "quantity": quantity, "accrued_hkd": value,
                           "late_final_fx": late, "known_date": source["amount_known_date"]})
        receivables = read(paths[2])
        locked = sum(e["amount"] for e in receivables if e["kind"] == "dividend" and e["date"] is None)
        total = sum(accrued.values())
        assert abs(total - locked) < 1e-7
        assert abs(total - row["cash_dividends_and_claims_accrued"]) < 1e-7
        accounts.append({"key": row["key"], "native_run_dir": str(run),
                         "accrued_dividends_hkd": total, "permanently_unspendable_dividend_claims_hkd": locked,
                         "native_absolute_profit_hkd": row["absolute_profit"],
                         "dividend_claims_as_fraction_of_profit": total / row["absolute_profit"],
                         "accrued_by_symbol": dict(sorted(accrued.items())),
                         "hsbc_held_dividend_events": hsbc_count,
                         "confirmed_late_final_fx_held_events": late_count,
                         "claims_using_late_final_fx_hkd": late_amount,
                         "interpretation": "Existing-path exposure only; not counterfactual profit or new backtest."})
    status = Counter(e["timing_admission"] for e in dividends)
    save("event_catalog.json", dividends)
    save("hsbc_primary_records.json", records)
    save("hsbc_reconciliation.json", comparisons)
    save("aia_primary_calendar.json", aia)
    save("hkex_primary_payment_amounts.json", hkex)
    save("other_date_candidates.json", date_candidates)
    save("native_feature_cash_reconciliation.json", {"source_path": str(feature_path), "rows": feature_audit,
         "interpretation": "Source-feature audit only; no recomputed factor ranking or strategy return."})
    save("native_account_exposure.json", accounts)
    save("held_event_exposure.json", detail)
    save("input_receipts.json", receipts)
    save("quality.json", {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "native_project_version": "0.1.18", "existing_native_accounts_read": len(accounts),
        "new_financial_backtests": 0, "new_factors": 0, "new_candidates": 0,
        "event_count": len(actions), "dividend_count": len(dividends),
        "other_actions_by_kind": dict(Counter(e["kind"] for e in actions if e["kind"] != "dividend")),
        "duplicate_event_keys": len(keys) - len(set(keys)),
        "dividend_date_min": min(e["date"] for e in dividends),
        "dividend_date_max": max(e["date"] for e in dividends),
        "missing_pay_dates": sum(e.get("pay_date") is None for e in dividends),
        "missing_original_amount_known_dates": sum("amount_known_date" not in e for e in actions if e["kind"] == "dividend"),
        "counts_by_symbol": dict(Counter(e["symbol"] for e in dividends)),
        "timing_admission_counts": dict(status),
        "hsbc_exact_exdate_and_final_amount_matches": sum(r["status"] == "EXDATE_AND_FINAL_AMOUNT_MATCH" for r in comparisons),
        "hsbc_confirmed_late_fx_dates": sum(r.get("final_fx_known_after_exdate", False) for r in comparisons),
        "aia_exact_exdate_paydate_pairs": sum(r["status"] == "EXDATE_AND_PAYDATE_MATCH" for r in date_candidates),
        "hkex_unadmitted_payment_amount_candidates": sum(r["status"] == "PAYDATE_AMOUNT_CANDIDATE_NOT_ADMITTED" for r in date_candidates),
        "actual_hsbc_feature_cash_rows_reconciled": len(feature_audit),
        "actual_hsbc_feature_rows_using_late_final_fx": sum(r["late_final_fx"] for r in feature_audit),
        "original_receipts_unchanged": all(sha(p) == digest for p, digest in receipts.items()),
        "full_point_in_time_dividend_contract": "NOT_ADMITTED",
        "financial_impact": "UNKNOWN_UNTIL_CAUSAL_NATIVE_RERUN; do not infer sign or size from frozen-path accruals",
        "sources": {str(p.relative_to(HERE)): sha(p) for p in sorted((HERE / "sources").iterdir()) if p.is_file()},
        "retained_failures": ["Initial read-only audit lookup used corporate_actions instead of hk_corporate_actions; corrected before any mutation or account creation.",
                              "CCB HTTPS snapshot failed certificate validation; certificate checks were not bypassed.",
                              "China Mobile issuer page snapshot returned HTTP403; no row admitted from unavailable content.",
                              "System pdftotext unavailable; local PDF rendered with bundled pdftoppm and official web text used."],
    })
    print(json.dumps(read(HERE / "quality.json"), indent=2))


if __name__ == "__main__":
    main()
