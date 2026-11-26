"""Local coded-P/S entity-pattern inputs; no stock returns or portfolio engine.

This adapts the rolling Appendix A1 rule in Cohen/Malloy/Pomorski, rather
than their absorbing main-table classification. SEC codes include private
transactions and reporting CIKs can be organizations. These are explicitly
reporting-entity pattern proxies, not authenticated opportunistic people.
"""
from decimal import Decimal, InvalidOperation
from pathlib import Path
import json
import re

import pandas as pd

from backtest.loaders.sec_insider import (
    SECInsiderAdmissionError, read_quarter, valid_quarter_url,
)


def _ciks(frame, column):
    values = frame[column]
    if not values.str.fullmatch(r"\d{1,10}").all() or values.astype("int64").le(0).any():
        raise SECInsiderAdmissionError("Positive numeric reporting/issuer CIK required")
    frame[column] = values.str.zfill(10)


def _positive(value):
    try:
        number = Decimal(value)
        return number.is_finite() and number > 0
    except (InvalidOperation, ValueError, TypeError):
        return False


def admitted_pattern_history(paths, *, expected_quarters):
    """Admit a contiguous original archive family without multiplying owners.

    Only original Form4 P/S rows enter pattern timing; all Form4/A metadata
    enter explicit quarantine. Prices and monetary values are never used.
    """
    expected = list(expected_quarters)
    if not expected or len(expected) != len(set(expected)):
        raise SECInsiderAdmissionError("Unique nonempty expected archive coverage required")
    if any(not re.fullmatch(r"20\d{2}q[1-4]", q) for q in expected):
        raise SECInsiderAdmissionError("Canonical SEC quarter names required")
    periods = [int(q[:4]) * 4 + int(q[-1]) - 1 for q in expected]
    if periods != list(range(periods[0], periods[-1] + 1)):
        raise SECInsiderAdmissionError("Complete ordered contiguous archive coverage required")
    by_quarter = {}
    for path in map(Path, paths):
        quarter = path.name.removesuffix("_form345.zip")
        if quarter in by_quarter:
            raise SECInsiderAdmissionError("Duplicate archive quarter")
        by_quarter[quarter] = path
    if set(by_quarter) != set(expected):
        raise SECInsiderAdmissionError("Missing/unexpected archive cannot mean zero activity")
    start = pd.Timestamp(f"{expected[0][:4]}-{(int(expected[0][-1])-1)*3+1:02d}-01")
    end = pd.Timestamp(f"{expected[-1][:4]}-{int(expected[-1][-1])*3:02d}-01") + pd.offsets.MonthEnd()
    frames, amendments, provenance, accession_keys = [], [], [], set()
    counts = dict(submissions=0, reporting_owner_rows=0, nonderivative_transactions=0)
    for quarter in expected:
        path = by_quarter[quarter]
        data = read_quarter(path)
        receipt = json.loads(path.with_suffix(path.suffix + ".receipt.json").read_text())
        if (receipt.get("status") != "CAPTURED" or receipt.get("http_status") != 200
                or receipt.get("sha256") != data["source_sha256"]
                or valid_quarter_url(receipt["url"]) != path.name):
            raise SECInsiderAdmissionError("Original successful SEC archive receipt/hash required")
        sub = data["tables"]["SUBMISSION.tsv"].copy()
        owners = data["tables"]["REPORTINGOWNER.tsv"].copy()
        tx = data["tables"]["NONDERIV_TRANS.tsv"]
        keys = set(sub.ACCESSION_NUMBER)
        if keys & accession_keys:
            raise SECInsiderAdmissionError("Cross-quarter filing key duplicate")
        # Per-quarter transaction/owner keys include accession, so unique global
        # accessions plus native per-quarter keys prove global key uniqueness.
        accession_keys.update(keys)
        _ciks(sub, "ISSUERCIK")
        _ciks(owners, "RPTOWNERCIK")
        if owners.duplicated(["ACCESSION_NUMBER", "RPTOWNERCIK"]).any():
            raise SECInsiderAdmissionError("Duplicate canonical reporting CIK")
        sub["filing_date"] = pd.to_datetime(sub.FILING_DATE, format="%d-%b-%Y", errors="raise")
        eod = sub.filing_date + pd.Timedelta(hours=23, minutes=59, seconds=59, milliseconds=999)
        sub["available_at"] = eod.dt.tz_localize("America/New_York").dt.tz_convert("UTC") + pd.Timedelta(hours=1)
        owner_sets = owners.groupby("ACCESSION_NUMBER").RPTOWNERCIK.agg(lambda x: tuple(sorted(x)))
        sub["owner_ids"] = sub.ACCESSION_NUMBER.map(owner_sets).map(lambda x: x if isinstance(x, tuple) else ())
        meta = sub[["ACCESSION_NUMBER", "ISSUERCIK", "DOCUMENT_TYPE", "filing_date", "available_at", "owner_ids"]]
        rows = tx.loc[tx.TRANS_CODE.isin(["P", "S"])].merge(meta, on="ACCESSION_NUMBER", validate="many_to_one")
        rows = rows.loc[rows.DOCUMENT_TYPE.eq("4")].copy()
        rows["transaction_date"] = pd.to_datetime(rows.TRANS_DATE, format="%d-%b-%Y", errors="coerce")
        rows["valid_timing_trade"] = (
            rows.transaction_date.notna() & rows.transaction_date.le(rows.filing_date)
            & rows.TRANS_SHARES.map(_positive)
            & ((rows.TRANS_CODE.eq("P") & rows.TRANS_ACQUIRED_DISP_CD.eq("A"))
               | (rows.TRANS_CODE.eq("S") & rows.TRANS_ACQUIRED_DISP_CD.eq("D")))
            & rows.owner_ids.map(len).eq(1)
        )
        rows["before_history_start"] = rows.transaction_date.lt(start)
        keep = ["ACCESSION_NUMBER", "NONDERIV_TRANS_SK", "ISSUERCIK", "SECURITY_TITLE", "TRANS_CODE",
                "filing_date", "available_at", "owner_ids", "transaction_date", "valid_timing_trade", "before_history_start"]
        frames.append(rows[keep])
        amendments.append(meta.loc[meta.DOCUMENT_TYPE.eq("4/A")].copy())
        counts["submissions"] += len(sub)
        counts["reporting_owner_rows"] += len(owners)
        counts["nonderivative_transactions"] += len(tx)
        provenance.append(dict(quarter=quarter, path=str(path), sha256=data["source_sha256"]))
    events = pd.concat(frames, ignore_index=True)
    amended = pd.concat(amendments, ignore_index=True)
    counts.update(original_coded_PS_rows=len(events), amendments=len(amended),
                  invalid_or_joint_PS_rows=int((~events.valid_timing_trade).sum()))
    return dict(events=events, amendments=amended, coverage_start=start,
                coverage_end=end, counts=counts, provenance=provenance,
                historical_first_seen_certified=False, original_open_market_filter_certified=False)


def quarantine_clocks(history):
    """Earliest public taint, never future/global lookahead."""
    actor, issuer = {}, {}
    def update(mapping, key, value):
        if key not in mapping or value < mapping[key]:
            mapping[key] = value
    invalid = history["events"].loc[~history["events"].valid_timing_trade]
    for frame in [invalid, history["amendments"]]:
        for row in frame.itertuples(index=False):
            if not row.owner_ids:
                update(issuer, row.ISSUERCIK, row.available_at)
            for owner in row.owner_ids:
                update(actor, owner, row.available_at)
    # An unknown-owner amendment can alter an unidentified actor's history.
    # Association becomes usable only after that actor/issuer filing is known.
    for row in history["events"].itertuples(index=False):
        if row.ISSUERCIK in issuer:
            clock = max(issuer[row.ISSUERCIK], row.available_at)
            for owner in row.owner_ids:
                update(actor, owner, clock)
    return actor, issuer


def annual_actor_states(history, *, years):
    """Rolling reclassification, carry only previously observed valid states.

    An annual state uses only rows available at that year's January1 clock.
    Original trade dates determine year/month; filing dates determine knowledge.
    """
    years = list(years)
    if (not years or years != list(range(years[0], years[-1] + 1))
            or years[0] < history["coverage_start"].year + 3
            or history["coverage_start"].month != 1
            or years[-1] > history["coverage_end"].year):
        raise SECInsiderAdmissionError("Consecutive annual states need three complete preceding covered years")
    events = history["events"]
    valid = events.loc[events.valid_timing_trade & ~events.before_history_start].copy()
    valid["actor"] = valid.owner_ids.map(lambda x: x[0])
    valid["trade_year"] = valid.transaction_date.dt.year
    valid["trade_month"] = valid.transaction_date.dt.month
    actor_taint, _ = quarantine_clocks(history)
    previous, records = {}, []
    for year in years:
        clock = pd.Timestamp(f"{year}-01-01", tz="America/New_York").tz_convert("UTC")
        known = events.loc[events.available_at.le(clock)]
        actors = {owner for owners in known.owner_ids for owner in owners}
        selected = valid.loc[valid.available_at.le(clock) & valid.trade_year.between(year-3, year-1)]
        monthsets = selected.groupby(["actor", "trade_year"]).trade_month.agg(frozenset).to_dict()
        for actor in sorted(actors):
            active = [monthsets.get((actor, y), frozenset()) for y in range(year-3, year)]
            complete = all(active)
            common = sorted(set.intersection(*(set(x) for x in active))) if complete else []
            old = previous.get(actor)
            if actor in actor_taint and actor_taint[actor] <= clock:
                status, basis, reason = "unknown", None, "known_unresolved_history"
            elif complete:
                status, basis, reason = "routine" if common else "nonroutine", year, "three_active_years"
            elif old and old[0] != "unknown":
                status, basis, reason = old[0], old[1], "carry_last_observed_classification"
            else:
                status, basis, reason = "unknown", None, "insufficient_observed_history"
            previous[actor] = (status, basis)
            records.append(dict(actor=actor, year=year, available_at=clock, status=status,
                                basis_year=basis, reason=reason, active_years=sum(bool(x) for x in active),
                                common_months=tuple(common)))
    result = pd.DataFrame(records)
    # A future unknown state must not change the dtype of earlier valid rows.
    result["basis_year"] = pd.array(result.basis_year, dtype="Int64")
    return result


def window_buyer_counts(history, states, *, issuers, decisions):
    """Issuer characteristics at actual decision close; no account/PnL logic.

    Three-month filing windows end at the prior calendar month end. The
    classification belongs to each transaction's year, not the decision year.
    A single uncertain current purchase makes both count characteristics unknown.
    """
    issuers = list(issuers)
    if len(issuers) != len(set(issuers)) or any(not re.fullmatch(r"\d{10}", x) for x in issuers):
        raise SECInsiderAdmissionError("Unique canonical issuer CIKs required")
    if states.duplicated(["actor", "year"]).any():
        raise SECInsiderAdmissionError("Unique annual actor states required")
    if not states.status.isin(["routine", "nonroutine", "unknown"]).all():
        raise SECInsiderAdmissionError("Explicit known/unknown annual state required")
    clocks = {year: pd.Timestamp(f"{year}-01-01", tz="America/New_York").tz_convert("UTC")
              for year in states.year.unique()}
    if not states.available_at.eq(states.year.map(clocks)).all():
        raise SECInsiderAdmissionError("Annual classification clock must be January1")
    lookup = {(r.actor, r.year): r.status for r in states.itertuples(index=False)}
    actor_taint, issuer_taint = quarantine_clocks(history)
    events, amendments = history["events"], history["amendments"]
    rows, audit = [], []
    for date in pd.DatetimeIndex(decisions):
        if date.tzinfo is not None or date != date.normalize():
            raise SECInsiderAdmissionError("Naive normalized decision session required")
        clock = (date + pd.Timedelta(hours=16)).tz_localize("America/New_York").tz_convert("UTC")
        end = date.to_period("M").start_time - pd.Timedelta(days=1)
        start = end - pd.DateOffset(months=3) + pd.Timedelta(days=1)
        if start < history["coverage_start"] or date > history["coverage_end"]:
            raise SECInsiderAdmissionError("Incomplete source coverage cannot produce zero buyer counts")
        selected = events.loc[events.TRANS_CODE.eq("P") & events.filing_date.between(start, end) & events.available_at.le(clock)]
        current_amends = amendments.loc[amendments.filing_date.ge(start) & amendments.available_at.le(clock)]
        blocked = set(current_amends.ISSUERCIK)
        blocked.update(issuer for issuer, at in issuer_taint.items() if at <= clock)
        groups = {issuer: part for issuer, part in selected.groupby("ISSUERCIK")}
        for issuer in issuers:
            buyers, nonroutine, reasons = set(), set(), set()
            if issuer in blocked:
                reasons.add("unresolved_issuer_amendment")
            part = groups.get(issuer)
            if part is not None:
                for event in part.itertuples(index=False):
                    if not event.valid_timing_trade or event.before_history_start:
                        reasons.add("uncertain_purchase_row")
                        continue
                    actor = event.owner_ids[0]
                    year = event.transaction_date.year
                    annual_clock = pd.Timestamp(f"{year}-01-01", tz="America/New_York").tz_convert("UTC")
                    if annual_clock > clock:
                        raise SECInsiderAdmissionError("Future annual state cannot classify earlier purchase")
                    if actor in actor_taint and actor_taint[actor] <= clock:
                        reasons.add("known_unresolved_actor")
                        continue
                    state = lookup.get((actor, year), "unknown")
                    if state == "unknown":
                        reasons.add("unclassified_purchase_actor")
                        continue
                    buyers.add(actor)
                    if state == "nonroutine":
                        nonroutine.add(actor)
            rows.append(dict(decision=date, issuer=issuer,
                             classified_buyers=None if reasons else len(buyers),
                             nonroutine_buyers=None if reasons else len(nonroutine),
                             uncertainty="|".join(sorted(reasons))))
        audit.append(dict(decision=str(date.date()), window_start=str(start.date()), window_end=str(end.date()),
                          public_cutoff=clock.isoformat(), source_P_rows=len(selected),
                          known_issuer_amendments_including_lag=len(current_amends)))
    return pd.DataFrame(rows), audit
