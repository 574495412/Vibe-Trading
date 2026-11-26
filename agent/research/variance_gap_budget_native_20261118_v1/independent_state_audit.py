"""Independent raw-source, state and actual-target audit; never computes NAV.

Only independent_state_audit.json is written.  A real worker subprocess records
its exit status, full report and stderr, and preserves previous attempts.
No native feature, loader, strategy, account or NAV owner is imported.
"""
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import time
import traceback

import exchange_calendars as xcals
import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "independent_state_audit.json"
PROTOCOL_SHA256 = "5975844caed38ef0c93f6118f166651b9b3d7dd5fabfe87b8e7899fdf07be103"


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def timestamp(value):
    return pd.Timestamp(value).isoformat()


def number_equal(left, right, tolerance=2e-14):
    left, right = float(left), float(right)
    if math.isnan(left) or math.isnan(right):
        return math.isnan(left) and math.isnan(right)
    return math.isfinite(left) and math.isfinite(right) and abs(left - right) <= tolerance


def json_safe(value):
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, (float, np.floating)):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, (np.integer, np.bool_)):
        return value.item()
    return value


def raw_sources(protocol, check, watched):
    """Read original chart quote.close and Cboe OHLC, without native loaders."""
    for name, item in protocol["inputs"].items():
        check("source_SHA:" + name, sha(item["path"]) == item["sha256"])
        watched[item["path"]] = item["sha256"]
    spy_path = Path(protocol["inputs"]["spy_close_csv"]["path"])
    spy = pd.read_csv(spy_path, index_col=0, parse_dates=True,
                      float_precision="round_trip")
    check("SPY_index_unique_ordered_naive", spy.index.is_unique
          and spy.index.is_monotonic_increasing and spy.index.tz is None
          and spy.index.equals(spy.index.normalize()))
    receipts_path = Path(protocol["inputs"]["spy_capture_receipts"]["path"])
    receipt = [r for r in read(receipts_path) if r.get("file") == "SPY_yahoo.json"]
    check("single_actual_SPY_GET200_receipt", len(receipt) == 1
          and receipt[0].get("status") == 200)
    receipt = receipt[0]
    original_path = receipts_path.parent / receipt["file"]
    watched[str(original_path)] = sha(original_path)
    check("SPY_original_GET_bytes_and_SHA", original_path.stat().st_size == receipt["bytes"]
          and sha(original_path) == receipt["sha256"])
    chart = read(original_path)["chart"]["result"][0]
    meta = chart["meta"]
    check("SPY_original_USD_ETF_identity", meta["currency"] == "USD"
          and meta["symbol"] == "SPY" and meta["instrumentType"] == "ETF")
    dates = (pd.to_datetime(chart["timestamp"], unit="s", utc=True)
             .tz_convert("America/New_York").tz_localize(None).normalize())
    original_close = pd.Series(chart["indicators"]["quote"][0]["close"],
                               index=dates, dtype=float)
    check("SPY_original_quote_dates_unique_ordered", original_close.index.is_unique
          and original_close.index.is_monotonic_increasing)
    original = original_close.reindex(spy.index).to_numpy()
    supplied = spy["close"].to_numpy(dtype=float)
    close_error = float(np.max(np.abs(original - supplied)))
    check("SPY_CSV_close_is_original_quote_close", bool(np.isfinite(original).all())
          and bool(np.isfinite(supplied).all()) and close_error <= 1e-12,
          cells=len(spy), max_absolute_error=close_error)
    # The scalar calculation below uses original quote.close.  CSV adjusted,
    # dividend and total_return columns do not enter any variance arithmetic.
    vix_path = Path(protocol["inputs"]["vix_csv"]["path"])
    vix = pd.read_csv(vix_path, dtype=str, keep_default_na=False)
    check("Cboe_exact_raw_schema", list(vix.columns) == ["DATE", "OPEN", "HIGH", "LOW", "CLOSE"])
    check("Cboe_exact_date_format", bool(vix.DATE.str.fullmatch(r"\d{2}/\d{2}/\d{4}").all()))
    vix.index = pd.DatetimeIndex(pd.to_datetime(vix.pop("DATE"), format="%m/%d/%Y"))
    check("Cboe_unique_ordered_dates", vix.index.is_unique and vix.index.is_monotonic_increasing)
    vix = vix.apply(pd.to_numeric, errors="coerce").astype(float)
    vix_valid = {}
    for day, row in vix.iterrows():
        values = [float(row[k]) for k in ["OPEN", "HIGH", "LOW", "CLOSE"]]
        vix_valid[day] = (all(math.isfinite(x) and x > 0 for x in values)
                          and values[1] >= max(values) and values[2] <= min(values))
    source_info = dict(
        SPY_csv=str(spy_path), SPY_original_capture=str(original_path),
        SPY_original_receipt=receipt, SPY_csv_rows=len(spy),
        SPY_original_quote_close_max_error=close_error,
        SPY_currency=meta["currency"], SPY_exchange=meta.get("fullExchangeName"),
        SPY_quote_close_only=True, ignored_columns=["adjclose", "dividend", "total_return"],
        SPY_source_split_events=len(chart.get("events", {}).get("splits", {})),
        VIX_raw_rows=len(vix), VIX_invalid_raw_rows=sum(not x for x in vix_valid.values()),
        current_vintage_not_first_seen=True,
        proxy_not_SPX_five_minute_or_original_VRP_or_EVRP=True,
        options_or_variance_swap_or_short_volatility_PnL_computed=False)
    return original_close, vix, vix_valid, source_info


def independent_states(protocol, spy, vix, vix_valid, check):
    """Scalar realized variance over every source month and its prior close."""
    cal = xcals.get_calendar("XNYS", start="2012-12-01", end="2026-10-15")
    source_axis = cal.sessions_in_range("2020-01-02", "2026-09-30")
    execution_axis = cal.sessions_in_range("2023-04-03", "2026-09-30")
    check("fixed_source_and_execution_XNYS_counts", len(source_axis) == 1695
          and len(execution_axis) == 877)
    executions = sorted(protocol["budget_by_execution"])
    check("42_original_monthly_execution_dates", len(executions) == 42
          and all(pd.Timestamp(d) in execution_axis for d in executions))
    records = []
    for execution in executions:
        day = pd.Timestamp(execution)
        decision = cal.previous_session(day)
        month = decision.to_period("M")
        month_axis = cal.sessions_in_range(month.start_time, month.end_time.normalize())
        prior = cal.previous_session(month_axis[0])
        required = pd.DatetimeIndex([prior]).append(month_axis)
        values = spy.reindex(required).to_numpy(dtype=float)
        source_prices_known = bool(np.isfinite(values).all() and (values > 0).all())
        valid_ratio_count = sum(math.isfinite(float(values[i])) and values[i] > 0
                                and math.isfinite(float(values[i - 1])) and values[i - 1] > 0
                                for i in range(1, len(values)))
        full_month = bool(decision == month_axis[-1]
                          and month == day.to_period("M") - 1
                          and protocol["budget_by_execution"][execution][0] == str(decision.date()))
        rv = (math.fsum(math.log(float(values[i]) / float(values[i - 1])) ** 2
                        for i in range(1, len(values))) if source_prices_known else math.nan)
        vix_known = bool(vix_valid.get(decision, False))
        vix_close = float(vix.at[decision, "CLOSE"]) if vix_known else math.nan
        iv = (vix_close / 100.) ** 2 / 12. if vix_known else math.nan
        spy_available = pd.Timestamp(cal.schedule.loc[decision, "close"]) + pd.Timedelta(hours=1)
        vix_available = (decision + pd.Timedelta(hours=17, minutes=15)).tz_localize(
            "America/New_York").tz_convert("UTC")
        available_at = max(spy_available, vix_available)
        execution_at = pd.Timestamp(cal.schedule.loc[day, "open"])
        known = bool(source_prices_known and full_month and vix_known
                     and available_at < execution_at and math.isfinite(rv) and math.isfinite(iv))
        gap = iv - rv if known else math.nan
        budget = (1. if gap > 0. else .5) if known else math.nan
        check("complete_month_prior_and_causal_clock:" + execution,
              full_month and available_at < execution_at,
              source_prices_known=source_prices_known, raw_vix_observation_known=vix_known,
              required_closes=len(required), missing_close_dates=[str(x.date()) for x in required.difference(spy.index)],
              decision=str(decision.date()), available_at=timestamp(available_at), execution_at=timestamp(execution_at))
        records.append(dict(execution=execution, decision=str(decision.date()),
            month=str(month), prior_close_session=str(prior.date()),
            month_first_session=str(month_axis[0].date()), month_last_session=str(month_axis[-1].date()),
            observations=len(month_axis), close_observations=len(required),
            finite_log_return_count=valid_ratio_count,
            realized_variance=rv, implied_variance=iv, variance_gap=gap,
            vix_close=vix_close, known=known, budget=budget,
            spy_available_at=timestamp(spy_available), vix_available_at=timestamp(vix_available),
            available_at=timestamp(available_at), execution_at=timestamp(execution_at)))
    count = dict(months=len(records), known=sum(r["known"] for r in records),
                 positive=sum(r["known"] and r["variance_gap"] > 0 for r in records),
                 nonpositive=sum(r["known"] and r["variance_gap"] <= 0 for r in records),
                 UNKNOWN=sum(not r["known"] for r in records),
                 total_monthly_log_returns=sum(r["observations"] for r in records))
    count["input_admitted"] = bool(count["known"] == 42 and count["positive"] >= 1
                                   and count["nonpositive"] >= 1)
    check("frozen_dispatch_admission_thresholds", protocol["data_admission"]["all_decisions_known"] == 42
          and protocol["data_admission"]["positive_months_min"] == 1
          and protocol["data_admission"]["nonpositive_months_min"] == 1, **count)
    return records, count, cal, execution_axis


def compare_prepared(protocol, records, check, watched, out):
    """Compare exact native monthly rows and the independently derived budget."""
    state_path = HERE / "runtime/monthly_states.csv"
    prepared_path = HERE / "prepared.json"
    states = pd.read_csv(state_path, index_col=0, parse_dates=True,
                         float_precision="round_trip")
    prepared = read(prepared_path)
    watched[str(state_path)] = sha(state_path)
    watched[str(prepared_path)] = sha(prepared_path)
    expected_axis = pd.DatetimeIndex([r["execution"] for r in records], name="execution")
    required = ["decision", "source_session", "vixpoint", "iv", "rv", "variance_gap",
                "observation_known", "reason", "spy_available_at", "vix_available_at",
                "joint_available_at", "execution_at", "rv_session_count"]
    check("native_monthly_state_axis_and_schema", states.index.equals(expected_axis)
          and all(c in states.columns for c in required), actual_rows=len(states),
          actual_columns=list(states.columns))
    check("native_explicit_boolean_knowledge", pd.api.types.is_bool_dtype(states.observation_known)
          and not states.observation_known.isna().any())
    numeric = {"vixpoint": "vix_close", "iv": "implied_variance", "rv": "realized_variance",
               "variance_gap": "variance_gap", "rv_session_count": "finite_log_return_count"}
    clocks = {"spy_available_at": "spy_available_at", "vix_available_at": "vix_available_at",
              "joint_available_at": "available_at", "execution_at": "execution_at"}
    maxima = {k: 0. for k in numeric}
    for expected in records:
        execution = expected["execution"]
        actual = states.loc[pd.Timestamp(execution)]
        dates_good = all(pd.Timestamp(actual[c]) == pd.Timestamp(expected["decision"])
                         for c in ["decision", "source_session"])
        knowledge_good = bool(actual.observation_known) == expected["known"]
        check("native_decision_source_knowledge:" + execution, dates_good and knowledge_good
              and (not expected["known"] or actual.reason == "known"))
        numbers_good = True
        for column, reference in numeric.items():
            left, right = float(actual[column]), float(expected[reference])
            numbers_good = numbers_good and number_equal(left, right)
            if math.isfinite(left) and math.isfinite(right):
                maxima[column] = max(maxima[column], abs(left - right))
        check("native_scalar_monthly_math:" + execution, numbers_good)
        check("native_joint_availability_clock:" + execution,
              all(pd.Timestamp(actual[c]) == pd.Timestamp(expected[k]) for c, k in clocks.items()))
        if not bool(actual.observation_known):
            check("native_UNKNOWN_gap_not_finite_or_half:" + execution,
                  pd.isna(actual.variance_gap)
                  and ("budget" not in actual.index or pd.isna(actual.budget)))
    out["native_monthly_math_max_errors"] = maxima
    out["native_monthly_UNKNOWN_count"] = int((~states.observation_known).sum())
    out["UNKNOWN_guard_scope"] = (
        "Checks actual UNKNOWN rows if any; no UNKNOWN actual row is not a synthetic missing-input guard test.")
    compare_schedules(protocol, records, prepared, check, watched, out)


def compare_schedules(protocol, records, prepared, check, watched, out):
    schedule_path = HERE / "runtime/exposure_schedules.json"
    schedules = read(schedule_path)
    watched[str(schedule_path)] = sha(schedule_path)
    check("prepared_actual_state_schedule_hash_links",
          Path(prepared["states_path"]).resolve() == (HERE / "runtime/monthly_states.csv").resolve()
          and prepared["states_sha256"] == sha(HERE / "runtime/monthly_states.csv")
          and Path(prepared["schedules_path"]).resolve() == schedule_path.resolve()
          and prepared["schedules_sha256"] == sha(schedule_path))
    known = sum(r["known"] for r in records)
    positive = sum(r["known"] and r["variance_gap"] > 0 for r in records)
    nonpositive = sum(r["known"] and r["variance_gap"] <= 0 for r in records)
    admitted = bool(known == 42 and positive >= 1 and nonpositive >= 1)
    check("prepared_admission_and_no_account_claims",
          prepared["status"] == "native_input_preparation_complete"
          and prepared["input_admitted"] is admitted
          and prepared["decisions"] == len(records) and prepared["known_decisions"] == known
          and prepared["positive_months"] == positive and prepared["nonpositive_months"] == nonpositive
          and prepared["unknown_decisions"] == len(records) - known
          and all(prepared[k] == 0 for k in ["new_Registry", "new_FA", "actual_accounts", "actual_benches"]))
    check("only_full_and_variance_gap_schedules", sorted(schedules) == ["full", "variance_gap"])
    maxima = {"full": 0., "variance_gap": 0.}
    for policy in ["full", "variance_gap"]:
        actual = schedules[policy]
        check("42_exact_original_schedule_dates:" + policy,
              sorted(actual) == sorted(protocol["budget_by_execution"]))
        for expected in records:
            execution = expected["execution"]
            decision, budget = actual[execution]
            reference = 1. if policy == "full" else expected["budget"]
            if math.isfinite(reference):
                error = abs(float(budget) - reference) if budget is not None else math.inf
                maxima[policy] = max(maxima[policy], error)
                valid = error <= 1e-14
            else:
                valid = budget is None
            check("source_budget_schedule:" + policy + ":" + execution,
                  decision == expected["decision"] and valid,
                  decision=decision, actual_budget=budget, independently_expected_budget=reference)
    out["schedule_max_errors"] = maxima
    out["schedule_rows_compared"] = 84
    # Recheck the native source panels actually delivered to the input owner.
    spy_path = HERE / "runtime/native_spy_quote_close.csv"
    vix_path = HERE / "runtime/native_vix_source.csv"
    for path in [spy_path, vix_path]:
        watched[str(path)] = sha(path)
    native_spy = pd.read_csv(spy_path, index_col=0, parse_dates=True, float_precision="round_trip")
    native_vix = pd.read_csv(vix_path, index_col=0, parse_dates=True, float_precision="round_trip")
    calendar = xcals.get_calendar("XNYS", start="2019-12-01", end="2026-10-15")
    expected_axis = calendar.sessions_in_range("2020-01-02", "2026-09-30")
    check("native_source_panels_exact1695_XNYS_axis", native_spy.index.equals(expected_axis)
          and native_vix.index.equals(expected_axis) and list(native_spy.columns) == ["close"])
    original_spy = pd.read_csv(protocol["inputs"]["spy_close_csv"]["path"], usecols=["date", "close"],
                               index_col=0, parse_dates=True, float_precision="round_trip").reindex(expected_axis)
    check("native_SPY_panel_exact_frozen_quote_close", native_spy.equals(original_spy))
    original_vix = pd.read_csv(protocol["inputs"]["vix_csv"]["path"])
    original_vix.index = pd.DatetimeIndex(pd.to_datetime(original_vix.pop("DATE"), format="%m/%d/%Y"))
    values = original_vix.reindex(expected_axis).to_numpy(dtype=float)
    good = (np.isfinite(values).all(axis=1) & (values > 0).all(axis=1)
            & (values[:, 1] >= np.max(values, axis=1)) & (values[:, 2] <= np.min(values, axis=1)))
    values[~good] = np.nan
    actual_values = native_vix[["vix_open", "vix_high", "vix_low", "vix_close"]].to_numpy(dtype=float)
    check("native_VIX_panel_exact_raw_OHLC_and_knowledge", np.array_equal(values, actual_values, equal_nan=True)
          and pd.api.types.is_bool_dtype(native_vix.observation_known)
          and np.array_equal(good, native_vix.observation_known.to_numpy()))
    available = (expected_axis + pd.Timedelta(hours=17, minutes=15)).tz_localize(
        "America/New_York").tz_convert("UTC")
    check("native_VIX_full1695_availability_clock", pd.DatetimeIndex(
        pd.to_datetime(native_vix.available_at, utc=True)).equals(available))
    out["full_source_panel_cells_compared"] = dict(SPY_close=1695, VIX_OHLC=6780,
                                                  VIX_known=1695, VIX_availability=1695)


def recorded_scores(artifacts, watched):
    """Rebuild ranks, own-bar lag and master-grid fill from raw native records."""
    frames = {}
    for path in sorted(artifacts.glob("ohlcv_*.csv")):
        frame = pd.read_csv(path, usecols=["trade_date", "open", "close", "decision_monthly", "score_monthly_baseline"],
                            float_precision="round_trip")
        frame.index = pd.DatetimeIndex(pd.to_datetime(frame.pop("trade_date")))
        if len(frame):
            if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
                raise ValueError("Recorded price dates are not unique and ordered: " + str(path))
            frames[path.stem.removeprefix("ohlcv_")] = frame
            watched[str(path)] = sha(path)
    names = sorted(frames)
    master = pd.DatetimeIndex(sorted(set().union(*(set(f.index) for f in frames.values()))))
    raw = pd.DataFrame({s: frames[s]["score_monthly_baseline"].where(
        frames[s]["decision_monthly"].eq(1.)) for s in names}, index=master)
    strength = pd.DataFrame(0., index=master, columns=names)
    for day in master:
        observed = raw.loc[day].dropna()
        ordered = sorted(observed.index, key=lambda s: (-float(observed[s]), s))
        for rank, symbol in enumerate(ordered):
            strength.at[day, symbol] = (len(names) - rank) / len(names)
    lagged = pd.DataFrame(np.nan, index=master, columns=names)
    for symbol in names:
        own = strength[symbol].reindex(frames[symbol].index).to_numpy()
        lagged.loc[frames[symbol].index, symbol] = np.r_[0., own[:-1]]
    return lagged.ffill(limit=5).fillna(0.), frames


def audit_actual_targets(protocol, records, calendar, check, watched, out):
    """Inspect actual funded states, target rows and signal fills, not a replay."""
    native_path = HERE / "native_results.json"
    native = read(native_path)
    watched[str(native_path)] = sha(native_path)
    accounts = native["accounts"]
    check("six_terminal_native_accounts", len(accounts) == 6
          and all(a.get("complete") is True for a in accounts),
          actual_accounts=len(accounts), completed=sum(a.get("complete") is True for a in accounts))
    expected_states = {r["execution"]: r for r in records}
    calls, fill_reports = [], []
    for account in accounts:
        policy, cost, key = account["policy"], account["cost"], account["key"]
        if not account.get("complete"):
            continue
        run = Path(account["run_dir"])
        artifacts = run / "artifacts"
        if policy == "baseline":
            different = []
            for relative, digest in protocol["original_financial_hashes"][cost].items():
                if sha(run / relative) != digest:
                    different.append(relative)
            check("actual_baseline_seven_financial_files_exact:" + key, not different,
                  different_files=different)
            continue
        check("only_frozen_new_policies:" + key, policy in ["full", "variance_gap"])
        trace_path = artifacts / "selector_state_trace.json"
        traces = read(trace_path)
        watched[str(trace_path)] = sha(trace_path)
        scores, frames = recorded_scores(artifacts, watched)
        actual_days = [str(pd.Timestamp(t["timestamp"]).date()) for t in traces]
        check("42_actual_selector_calls:" + key, len(traces) == 42
              and actual_days == sorted(expected_states), actual_trace_count=len(traces))
        target_path = artifacts / "target_positions.csv"
        targets = pd.read_csv(target_path, index_col=0, parse_dates=True,
                              float_precision="round_trip")
        watched[str(target_path)] = sha(target_path)
        check("actual_target_full877_axis:" + key,
              targets.index.equals(calendar.sessions_in_range("2023-04-03", "2026-09-30")))
        for trace in traces:
            day = pd.Timestamp(trace["timestamp"]).normalize()
            execution = str(day.date())
            expected = expected_states[execution]
            state = trace["state"]
            available = scores.loc[day]
            ordered = sorted((s for s in available.index if available[s] > 0.),
                             key=lambda s: (-float(available[s]), s))
            held = {s for s, position in state["positions"].items() if float(position["size"]) > 1e-9}
            incumbents = [s for s in ordered if s in held][:10]
            protected = set(incumbents[:max(0, len(incumbents) - 1)])
            additions = [s for s in ordered if s not in protected][:10 - len(protected)]
            selected = sorted(protected.union(additions)) if len(ordered) >= 10 else []
            budget = 1. if policy == "full" else expected["budget"]
            actual = trace["selected"]
            check("funded_Top10_drop1_members:" + key + ":" + execution,
                  sorted(actual) == selected and len(selected) == 10,
                  held_before=sorted(held), protected=sorted(protected), expected=selected, actual=sorted(actual))
            weight_error = max((abs(float(actual[s]) - budget / 10.) for s in actual), default=math.inf)
            check("source_state_budget_actual_equal_weights:" + key + ":" + execution,
                  expected["known"] and math.isfinite(budget) and weight_error <= 1e-14
                  and abs(math.fsum(float(x) for x in actual.values()) - budget) <= 1e-14,
                  actual_target_mass=math.fsum(float(x) for x in actual.values()),
                  expected_budget=budget, max_weight_error=weight_error)
            target = targets.loc[day]
            target_map = {s: float(v) for s, v in target.items() if math.isfinite(float(v)) and float(v) != 0.}
            target_error = max((abs(target_map.get(s, 0.) - float(actual.get(s, 0.)))
                                for s in set(target_map).union(actual)), default=0.)
            check("selector_matches_native_target_record:" + key + ":" + execution,
                  target_error <= 1e-14 and sorted(target_map) == selected,
                  max_absolute_error=target_error)
            clock_good = (pd.Timestamp(expected["available_at"]) < pd.Timestamp(expected["execution_at"])
                          and calendar.previous_session(day) == pd.Timestamp(expected["decision"]))
            check("actual_target_uses_prior_known_state:" + key + ":" + execution, clock_good)
            calls.append(dict(account_key=key, policy=policy, cost=cost, execution=execution,
                decision=expected["decision"], known=expected["known"], budget=budget,
                selected=selected, held_before=sorted(held), protected=sorted(protected),
                actual_weights=actual, max_weight_error=weight_error,
                target_record_max_error=target_error))
        # All ordinary signal and same-direction target_rebalance fills use
        # the recorded open. Native terminal liquidation uses the final close.
        # No target-to-shares replay, cash ledger or equity is built.
        fill_path = artifacts / "fills.jsonl"
        fills = [json.loads(line) for line in fill_path.read_text().splitlines() if line.strip()]
        watched[str(fill_path)] = sha(fill_path)
        multiplier = 1. if cost == "standard" else 2.
        fee_error, price_error, terminal_price_error, notional_error = 0., 0., 0., 0.
        excluded, non_monthly, nonwhole, short, invalid = [], [], [], [], []
        reason_counts = {}
        for index, fill in enumerate(fills):
            symbol = fill["symbol"]
            day = pd.Timestamp(fill["timestamp"]).normalize()
            quantity = float(fill["signed_quantity"])
            price = float(fill["execution_price"])
            notional = float(fill["notional"])
            fee = float(fill["fee"])
            reason = fill.get("reason")
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
            if not all(math.isfinite(v) for v in [quantity, price, notional, fee]):
                invalid.append(index)
                continue
            nonwhole.extend([index] if abs(quantity - round(quantity)) > 1e-9 else [])
            short.extend([index] if fill.get("action") in ["short", "open_short"] else [])
            notional_error = max(notional_error, abs(abs(quantity) * price - notional))
            fee_error = max(fee_error, abs(max(protocol["account"]["minimum_fee"] * multiplier,
                                             notional * protocol["account"]["commission"] * multiplier) - fee))
            if reason == "end_of_backtest":
                if str(day.date()) != protocol["account"]["end"] or quantity >= 0:
                    invalid.append(index)
                close_price = float(frames[symbol].at[day, "close"])
                expected_price = close_price * (1. - protocol["account"]["slippage"] * multiplier)
                terminal_price_error = max(terminal_price_error, abs(expected_price - price))
                continue
            if reason not in ["signal", "target_rebalance"]:
                excluded.append(dict(index=index, reason=reason, symbol=symbol))
                continue
            if str(day.date()) not in expected_states:
                non_monthly.append(index)
            open_price = float(frames[symbol].at[day, "open"])
            expected_price = open_price * (1. + math.copysign(protocol["account"]["slippage"] * multiplier, quantity))
            price_error = max(price_error, abs(expected_price - price))
        check("actual_fills_frozen_open_cost_contract:" + key,
              not invalid and not nonwhole and not short and not non_monthly and not excluded
              and fee_error <= 1e-9 and price_error <= 1e-9
              and terminal_price_error <= 1e-9 and notional_error <= 1e-8,
              fills=len(fills), invalid_fills=invalid, nonwhole_fills=nonwhole,
              short_fills=short, nonmonthly_open_fills=non_monthly, fill_reason_counts=reason_counts,
              maximum_fee_error=fee_error, maximum_open_fill_price_error=price_error,
              maximum_terminal_close_price_error=terminal_price_error,
              maximum_notional_error=notional_error, excluded_price_checks=excluded)
        fill_reports.append(dict(account_key=key, fills=len(fills),
            maximum_fee_error=fee_error, maximum_open_fill_price_error=price_error,
            maximum_terminal_close_price_error=terminal_price_error,
            maximum_notional_error=notional_error, fill_reason_counts=reason_counts,
            excluded_price_checks=excluded))
    counts = {policy: sum(c["policy"] == policy for c in calls) for policy in ["full", "variance_gap"]}
    check("actual_84_full_plus84_gap_selector_calls", counts == {"full": 84, "variance_gap": 84}, **counts)
    out["actual_selector_calls"] = calls
    out["actual_selector_call_counts"] = counts
    out["actual_fill_diagnostics"] = fill_reports
    out["actual_fills_count"] = sum(r["fills"] for r in fill_reports)
    out["audit_fill_coverage_correction"] = (
        "Initial actual audit checked prices only for signal; it excluded target_rebalance and end_of_backtest "
        "from price checks while checking their quantities/fees/notionals. That full initial actual report is "
        "retained in attempt_history. This audit covers all three actual reasons and rejects any unexamined reason. "
        "Only this audit script changed; no owner, input, protocol, schedule or account was rerun or changed.")


def audit(states_only=False):
    started = time.monotonic()
    out = dict(status="running", checks=[], checks_failed=0,
               phase="source_states" if states_only else "source_states_actual_targets",
               account_NAV_computed=False, independent_account_created=False)

    def check(name, passed, **details):
        passed = bool(passed)
        out["checks"].append(dict(name=name, passed=passed, **details))
        out["checks_failed"] += int(not passed)

    watched = {}
    try:
        protocol_path = HERE / "protocol.json"
        protocol = read(protocol_path)
        watched[str(protocol_path)] = sha(protocol_path)
        check("exact_frozen_protocol_SHA", sha(protocol_path) == PROTOCOL_SHA256)
        spy, vix, valid, out["source"] = raw_sources(protocol, check, watched)
        records, out["state_counts"], calendar, execution_axis = independent_states(
            protocol, spy, vix, valid, check)
        out["independent_monthly_states"] = records
        compare_prepared(protocol, records, check, watched, out)
        if not states_only:
            audit_actual_targets(protocol, records, calendar, check, watched, out)
        for path, digest in protocol["original14financial_files_exact"].items():
            check("old_financial_SHA_unchanged:" + path, sha(path) == digest)
        changed = [path for path, digest in watched.items() if sha(path) != digest]
        check("all_read_sources_and_actual_artifacts_unchanged", not changed, changed_paths=changed)
        out["source_evidence_hashes"] = watched
        out["audit_script_sha256"] = sha(__file__)
        out["status"] = ("failed" if out["checks_failed"] else
                         "passed_source_states_native_pending" if states_only else "passed")
    except Exception:
        out["status"] = "failed"
        out["checks_failed"] += 1
        out["exception"] = traceback.format_exc()
    out["finished_at"] = datetime.now(timezone.utc).isoformat()
    out["elapsed_seconds"] = time.monotonic() - started
    return out


def main():
    if "--worker" in sys.argv:
        report = audit(states_only="--states-only" in sys.argv)
        print(json.dumps(json_safe(report), ensure_ascii=False, allow_nan=False))
        return 1 if report["checks_failed"] else 0
    previous = read(OUTPUT) if OUTPUT.exists() else None
    began = datetime.now(timezone.utc).isoformat()
    command = [sys.executable, str(Path(__file__).resolve()), "--worker"]
    if "--states-only" in sys.argv:
        command.append("--states-only")
    actual = subprocess.run(command, capture_output=True, text=True)
    try:
        result = json.loads(actual.stdout)
    except Exception:
        result = dict(status="failed", checks=[], checks_failed=1,
                      worker_stdout=actual.stdout, parse_exception=traceback.format_exc())
    history = []
    if previous is not None:
        history = previous.pop("attempt_history", []) + [previous]
    result["attempt_history"] = history
    result["actual_subprocess"] = dict(command=command, began_at=began,
        finished_at=datetime.now(timezone.utc).isoformat(), exit_code=actual.returncode,
        stdout_bytes=len(actual.stdout.encode()), stderr=actual.stderr)
    OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    print(json.dumps({k: result.get(k) for k in ["status", "checks_failed", "state_counts", "actual_subprocess"]},
                     ensure_ascii=False))
    return actual.returncode if actual.returncode else int(result["checks_failed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
