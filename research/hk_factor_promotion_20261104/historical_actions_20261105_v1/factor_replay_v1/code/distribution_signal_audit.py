"""Isolated known-distribution signal repair; never writes account/forward state.

The corrected index is a gross reinvestment signal convention. A child share's
ex-date market value is not cash, a disposal, a broker credit, or certified NAV.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path

import numpy as np
import pandas as pd

import run

ROOT = Path(__file__).resolve().parent
YAHOO = ROOT / "data/capture_20261104_v2"
TENCENT = ROOT / "data/tencent_20261104"


def gross_index(frame, distributions):
    """Causal, gap-preserving gross index; event values are HKD per parent share."""
    index = []
    previous = None
    value = 100.0
    for day, row in frame.iterrows():
        extra = distributions.get(day, 0.0)
        if not np.isfinite(extra) or extra < 0:
            raise ValueError("Missing or invalid noncash distribution valuation")
        if not row.valid:
            if day in distributions:
                raise ValueError("Unknown parent price at distribution boundary")
            index.append(float("nan"))
            previous = None
            continue
        if day in distributions and previous is None:
            raise ValueError("Unknown pre-distribution parent close")
        value = 100.0 if previous is None else value * (row.close + row.dividend + extra) / previous
        index.append(value)
        previous = row.close
    if set(distributions).difference(frame.index):
        raise ValueError("Distribution does not map to a known calendar session")
    return pd.Series(index, index=frame.index, name="total_return_index")


def child_frames(root, symbol):
    raw = root / "raw"
    sec = "hk" + symbol.removesuffix(".HK").zfill(5)
    rows = []
    for path in sorted(raw.glob(f"{symbol}_tencent_*.json")):
        if path.name.endswith(".receipt.json"):
            continue
        source = json.loads(path.read_text())
        if source["code"] != 0:
            raise ValueError("Tencent source error")
        year = path.stem.rsplit("_", 1)[1]
        rows += [r[:6] for r in source["data"][sec]["day"] if r[0].startswith(year) and r[0] < "2026-11-05"]
    t = pd.DataFrame(rows, columns=["date", "open", "close", "high", "low", "volume"]).set_index("date").astype(float)
    y = json.loads((raw / f"{symbol}_yahoo.json").read_text())["chart"]["result"][0]
    if any(y["meta"].get(k) != v for k, v in {"symbol": symbol, "currency": "HKD", "exchangeName": "HKG"}.items()):
        raise ValueError("Child security identity/currency mismatch")
    days = pd.to_datetime(y["timestamp"], unit="s", utc=True).tz_convert("Asia/Hong_Kong").strftime("%Y-%m-%d")
    yf = pd.DataFrame(y["indicators"]["quote"][0], index=days)
    yf.index.name = "date"
    if not t.index.is_unique or not t.index.is_monotonic_increasing or not yf.index.is_unique or not yf.index.is_monotonic_increasing:
        raise ValueError("Non-unique or unordered child prices")
    return t, yf, y.get("events", {})


def check_boundary(t, y, day):
    # Tiny vendor float encoding differences are admitted only for this signal
    # diagnostic. This is not an execution-price or full-history admission rule.
    fields = ["open", "high", "low", "close"]
    a, b = t.loc[day, fields], y.loc[day, fields]
    if not np.isfinite(a).all() or not np.isfinite(b).all() or (a <= 0).any() or (b <= 0).any():
        raise ValueError("Missing child boundary prices")
    if a.high < max(a.open, a.low, a.close) or a.low > min(a.open, a.high, a.close):
        raise ValueError("Invalid child price envelope")
    if float((a-b).abs().max()) > .001:
        raise ValueError("Child boundary sources conflict")
    return {"date": day, "tencent": {k: float(v) for k, v in a.items()},
            "yahoo": {k: float(v) for k, v in b.items()},
            "max_price_difference_hkd": float((a-b).abs().max()),
            "source_check_tolerance_hkd": .001, "both_positive_volume": bool(t.at[day, "volume"] > 0 and y.at[day, "volume"] > 0)}


def main(root):
    root = Path(root).resolve()
    if (root / "signal_registration.json").exists():
        raise FileExistsError("Use an independent new analysis folder; never overwrite")
    manifest = json.loads((root / "manifest.json").read_text())
    for r in manifest["responses"]:
        if r["status"] != "downloaded_unadmitted" or run.sha(root/"raw"/r["file"]) != r["sha256"]:
            raise ValueError("Incomplete or changed captured source")
    files = [Path(__file__), ROOT/"run.py", ROOT/"protocol.json", ROOT/"source_amendment_v1.json",
             Path(run.calendar_module.__file__), ROOT.parents[1]/"agent/src/factors/base.py",
             ROOT/"supplement_2026_20261105_v1/known_actions.json", root/"registration.json", root/"manifest.json"]
    files += [Path(m.__file__) for m in run.MODULES]
    for folder in (YAHOO, TENCENT):
        files += [folder/"manifest.json", *sorted(folder.glob("*.csv"))]
    files += sorted((ROOT/"results_v2").glob("*bps.json"))
    files += [root/"raw"/r["file"] for r in manifest["responses"]]
    files += [ROOT/"data/company_actions_20261105/meituan_declaration.pdf",
              ROOT/"data/company_actions_20261105/jd_interim2022.pdf"]
    frozen = {str(p.resolve()): run.sha(p) for p in files}
    run.write(root/"signal_registration.json", {
        "registered_at_utc": datetime.now(timezone.utc).isoformat(), "files": frozen,
        "method": "Original fixed monthly factor rules; only add verified child ex-date market value to parent gross signal index. No account-return recomputation.",
        "decision_range": ["2018-12-31", "2026-11-04"], "comparison_tolerance": 1e-8,
        "boundary_price_tolerance_hkd": .001, "source_vintage": "current retrospective",
        "orders_enabled": False, "promotion": "NOT_PROMOTED"})
    p, cal, frames, quality = run.inputs(YAHOO, TENCENT)
    old_scores, _ = run.score_panels(p, frames)
    original = frames["0700.HK"].copy()
    actions = json.loads((ROOT/"supplement_2026_20261105_v1/known_actions.json").read_text())
    # The archived source-action report is a list of the two known events.
    if not isinstance(actions, list) or len(actions) != 2:
        raise ValueError("Unexpected known-action inventory")
    derived = root/"derived"
    derived.mkdir()
    records, price_audits, extra = [], [], {}
    for action in actions:
        symbol, day = action["child_symbol"], action["ex_date"]
        pay = "2022-03-25" if symbol == "9618.HK" else "2023-03-24"
        doc = "jd_payment.pdf" if symbol == "9618.HK" else "meituan_payment.pdf"
        t, y, events = child_frames(root, symbol)
        t.to_csv(derived/(symbol+"_tencent.csv"))
        y.to_csv(derived/(symbol+"_yahoo.csv"))
        ex_check, pay_check = check_boundary(t,y,day), check_boundary(t,y,pay)
        ratio = action["ratio_numerator"] / action["ratio_denominator"]
        value = float(t.at[day,"close"])*ratio
        if pd.Timestamp(day) in extra:
            raise ValueError("Duplicate distribution boundary")
        extra[pd.Timestamp(day)] = value
        parent_i = original.index.get_loc(pd.Timestamp(day))
        prev, current = original.iloc[parent_i-1], original.iloc[parent_i]
        rec = {**action, "child_ex_date_close_hkd": float(t.at[day,"close"]),
               "gross_noncash_value_per_parent_share_hkd": value,
               "parent_previous_close_hkd": float(prev.close), "parent_ex_date_close_hkd": float(current.close),
               "unrepaired_one_day_return": float((current.close+current.dividend)/prev.close-1),
               "repaired_gross_one_day_return": float((current.close+current.dividend+value)/prev.close-1),
               "share_certificate_dispatch_date": pay, "dispatch_proof": doc, "dispatch_proof_sha256": run.sha(root/"raw"/doc),
               "dispatch_pdf_pages": [1,2], "fractional_pool_disposal_completed_date": pay,
               "fractional_net_proceeds_threshold_hkd": 100,
               "known_payment_detail": "Issuer confirms fractional pool disposal completed; exact net unit proceeds, individual account cash amount and broker credit timestamp are not supplied.",
               "share_delivery_to_model_account_at": None, "cash_payment_to_model_account_at": None,
               "full_broker_and_odd_lot_execution_certified": False,
               "distribution_in_specie_supported_by_account": False,
               "used_in_corrected_signal_index": True}
        records.append(rec)
        expected = cal.index[(cal.index>=t.index[0]) & (cal.index<"2026-11-05")].strftime("%Y-%m-%d")
        common = t.index.intersection(y.index)
        differences = (t.loc[common,["open","high","low","close"]]-y.loc[common,["open","high","low","close"]]).abs()
        invalid_y = ~np.isfinite(y[["open","high","low","close"]]).all(axis=1) | (y.volume.fillna(0)<=0)
        invalid_t = ~np.isfinite(t[["open","high","low","close"]]).all(axis=1) | (t.volume.fillna(0)<=0)
        price_audits.append({"symbol":symbol,"tencent_rows":len(t),"yahoo_rows":len(y),
                            "expected_calendar_rows":len(expected),"missing_tencent_dates":expected.difference(t.index).tolist(),
                            "missing_yahoo_dates":expected.difference(y.index).tolist(),
                            "extra_tencent_dates":t.index.difference(expected).tolist(),"extra_yahoo_dates":y.index.difference(expected).tolist(),
                            "invalid_tencent_dates":t.index[invalid_t].tolist(),"invalid_yahoo_dates":y.index[invalid_y].tolist(),
                            "ohlc_disagreement_over_0_001_dates":differences.index[(differences>.001).any(axis=1)].tolist(),
                            "yahoo_corporate_action_events":events,"boundary_checks":[ex_check,pay_check],
                            "all_history_execution_admitted":False})
    repaired = gross_index(original, extra)
    frames["0700.HK"]["total_return_index"] = repaired
    new_scores, checks = run.score_panels(p,frames)
    comparison = original[["close","dividend","valid","total_return_index"]].rename(columns={"total_return_index":"old_index"})
    comparison["noncash_value_per_share"] = pd.Series(extra).reindex(comparison.index).fillna(0)
    comparison["corrected_index"] = repaired
    comparison.to_csv(derived/"0700_signal_index.csv")
    dates = sorted(d for d in run.monthly_dates(cal) if pd.Timestamp("2018-12-31") <= d <= pd.Timestamp("2026-11-04"))
    summaries, decisions = {}, []
    for name in old_scores:
        changed, values_changed, unknown = [], [], []
        for day in dates:
            old, new = old_scores[name].loc[day], new_scores[name].loc[day]
            ow, nw = run.pick(p,frames,old_scores,name,day), run.pick(p,frames,new_scores,name,day)
            delta = None if old.isna().any() or new.isna().any() else float((old-new).abs().max())
            if delta is None: unknown.append(str(day.date()))
            elif delta>1e-8: values_changed.append(str(day.date()))
            if ow != nw: changed.append(str(day.date()))
            decisions.append({"factor":name,"date":str(day.date()),"old_weights":ow,"corrected_weights":nw,
                              "weights_changed":ow!=nw,"max_absolute_zscore_difference":delta,
                              "old_scores":{s:None if pd.isna(v) else float(v) for s,v in old.items()},
                              "corrected_scores":{s:None if pd.isna(v) else float(v) for s,v in new.items()}})
        summaries[name] = {"monthly_decisions":len(dates),"weights_changed_dates":changed,
                           "score_changed_over_tolerance_dates":values_changed,"unknown_dates":unknown}
    # Quantify the old inventory omission only; this is NOT a repaired NAV path.
    proxy = []
    for path in sorted((ROOT/"results_v2").glob("*bps.json")):
        account = json.loads(path.read_text())
        for action in records:
            q = sum((Decimal(str(f["quantity"])) * (1 if f["side"]=="BUY" else -1)
                     for f in account["fills"] if f["symbol"]=="0700.HK" and f["date"]<action["ex_date"]),Decimal(0))
            material = abs(q)>Decimal("1e-10")
            proxy.append({"account":path.stem,"child":action["child_symbol"],"ex_date":action["ex_date"],
                          "frozen_parent_shares":str(q),"material_at_original_tolerance":material,
                          "fractional_gross_market_value_proxy_hkd":str(q*Decimal(str(action["child_ex_date_close_hkd"]))/Decimal(action["ratio_denominator"])),
                          "actual_cash_payment_hkd":None,"actual_delivered_whole_child_shares":None,
                          "meaning":"Frozen fractional inventory times gross ex-date child market value only; not cash, actual entitlement, NAV repair, or a future loss bound."})
    run.write(root/"actions.json", records)
    run.write(root/"price_quality.json", price_audits)
    run.write(root/"monthly_signal_comparison.json", decisions)
    run.write(root/"frozen_inventory_value_proxies.json", proxy)
    run.write(root/"signal_summary.json", {"generated_at_utc":datetime.now(timezone.utc).isoformat(),
                "factors":summaries,"prefix_checks":checks,"orders_enabled":False,"promotion":"NOT_PROMOTED",
                "all_actions_complete":False,"account_returns_recomputed":False,
                "scope":"Two known noncash actions only; current retrospective source vintage. No policy or live-account changes."})
    if any(run.sha(path)!=digest for path,digest in frozen.items()):
        raise ValueError("Registered input/code changed during run")
    print(json.dumps(summaries,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    main(parser.parse_args().root)
