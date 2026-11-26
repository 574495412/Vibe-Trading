"""Collect dated successor/alias inputs; children are not a new selection pool."""
from datetime import datetime, timezone
import argparse
from pathlib import Path

from backtest.loaders import sina_loader
from backtest.loaders._http import throttled_get
from common import HERE, read, save, sha

ROLES = {
    "CTRA":"COG same-issuer parent code continuation",
    "BBWI":"LB same-issuer parent continuation plus separate VSCO distribution",
    "FBIN":"FBHS same-issuer parent continuation plus separate MBI distribution",
    "DINO":"HFC successor shares", "CP":"KSU stock component", "TDY":"FLIR stock component",
    "ADI":"MXIM stock component", "AMD":"XLNX stock component", "PLD":"DRE stock component",
    "MTB":"PBCT stock component", "SPGI":"INFO stock component", "AZN":"ALXN ADS alternative",
    "WBD":"DISCA/DISCK common share reclassification", "VSCO":"LB distributed child", "MBC":"FBHS distributed child",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True, choices=("successor_quotes_v1", "successor_quotes_v2"))
    stage = parser.parse_args().stage
    out = HERE / "runtime" / stage
    out.mkdir(exist_ok=False)
    save(out / "plan.json", dict(created_at=datetime.now(timezone.utc).isoformat(), roles=ROLES,
        symbols=list(ROLES), start="2019-01-01", end="2022-12-31", producer="Native Sina JSONP raw client",
        legal_roles_are_separate_from_quote_coverage=True, all_child_selection_scores_remain_unknown=True,
        same_provider_not_independent_verification=True, no_strategy_or_account_admission=True))
    old = HERE.parent / "us_pre2021_security_continuity_20261111_v1/runtime/sina_cohort_v1/receipts.json"
    cached = {r["symbol"]:r for r in read(old) if r["status"] == "captured"}
    if stage == "successor_quotes_v2":
        prior = read(HERE / "runtime/successor_quotes_v1/receipts.json")
        cached.update({r["symbol"]:r for r in prior if r["status"] == "captured" and r["symbol"] != "MBI"})
        wrong = next(r for r in prior if r["symbol"] == "MBI")
        save(HERE / "successor_identity_correction.json", dict(rejected_request=wrong,
            rejection_reason="Original issuer news says MBC for MasterBrand; MBI request targeted a different security",
            original_source="https://www.sec.gov/Archives/edgar/data/1519751/000119312522306146/d420098dex991.htm",
            corrected_symbol="MBC", old_request_and_response_retained=True, wrong_security_used_in_accounts=False))
    rows = []
    for symbol, role in ROLES.items():
        row = dict(symbol=symbol, role=role)
        try:
            if symbol in cached:
                source = cached[symbol]
                assert sha(source["raw_path"]) == source["raw_sha256"] and sha(source["path"]) == source["sha256"]
                row.update({k:source[k] for k in ("raw_path","raw_sha256","path","sha256","rows","first","last")},
                           status="captured", reused_exact_source=True)
            else:
                response = throttled_get(sina_loader._BASE_URL, host_key=sina_loader._HOST_KEY,
                    min_interval=sina_loader.resolve_min_interval(sina_loader._MIN_INTERVAL_ENV,sina_loader._DEFAULT_MIN_INTERVAL),
                    params={"symbol":symbol}, headers={"Referer":"https://stock.finance.sina.com.cn/"})
                path = out / (symbol + ".jsonp")
                path.write_bytes(response.content)
                row.update(raw_path=str(path), raw_sha256=sha(path), http_status=response.status_code, reused_exact_source=False)
                response.raise_for_status()
                bars = sina_loader._strip_jsonp(response.text)
                frame = sina_loader._bars_to_frame(bars, "2019-01-01", "2022-12-31")
                if frame is None or frame.empty:
                    row.update(status="no_requested_window_history", raw_bars=len(bars))
                else:
                    path = out / (symbol + ".csv")
                    frame.to_csv(path,index_label="date")
                    row.update(status="captured", path=str(path), sha256=sha(path), rows=len(frame),
                        first=str(frame.index[0].date()), last=str(frame.index[-1].date()))
        except Exception as error:
            row.update(status="failure_retained", error_type=type(error).__name__)
        rows.append(row)
        save(out / "receipts.json", rows)
        print("SUCCESSOR_QUOTE", symbol, row["status"], row.get("rows"), flush=True)
        if row.get("http_status") in (403,429): break


if __name__ == "__main__": main()
