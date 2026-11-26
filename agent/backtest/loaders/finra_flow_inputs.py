"""Native full-corpus custody and exact-symbol flow panels, no factor or NAV."""

import csv
import gzip
import hashlib
import json
from pathlib import Path

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from backtest.loaders.finra_short_volume import parse_consolidated_daily


def _read(path):
    return json.loads(Path(path).read_text())


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require_complete_flow_capture(study):
    """No partial financial inputs; preserve the audited identifier-only fix."""
    study=Path(study)
    terminal=_read(study/"runtime/capture_terminal.json")
    plan=_read(study/"capture_plan.json")
    process=_read(study/"runtime/capture_process.json")
    protocol=_read(study/"protocol.json")
    if terminal["status"]!="complete" or not terminal.get("all_planned_days_attempted"):
        raise ValueError("Complete source-capture terminal required")
    if terminal["completed"]!=terminal["total"] or terminal["total"]!=len(plan["source_sessions"]):
        raise ValueError("Full frozen source calendar required")
    if _sha(study/"capture_plan.json")!=process["plan_sha256"]:
        raise ValueError("Capture calendar drift")
    for file,digest in process["owner_hashes"].items():
        if _sha(file)!=digest:
            raise ValueError("Captured source-owner drift")
    if _sha(study/"protocol.json")!=process["protocol_sha256"]:
        correction=_read(study/"registry_identifier_correction.json")
        original_path=study/correction["old_version"]
        original=_read(original_path)
        if (_sha(original_path)!=process["protocol_sha256"] or correction["old_protocol_sha256"]!=process["protocol_sha256"]
                or correction["new_protocol_sha256"]!=_sha(study/"protocol.json")):
            raise ValueError("Unproven input-protocol amendment")
        previous=dict(original);current=dict(protocol)
        old_ids=previous.pop("factor_ids");new_ids=current.pop("factor_ids")
        if previous!=current or old_ids!=[correction["old_id"]] or new_ids!=[correction["new_id"]]:
            raise ValueError("Only audited Registry identifier shortening is allowed")
    results=_read(study/"runtime/capture_results.json")
    if [r["trade_date"] for r in results]!=plan["source_sessions"]:
        raise ValueError("Exact complete ordered capture-results calendar required")
    return dict(protocol=protocol,plan=plan,process=process,terminal=terminal,results=results)


def flow_daily_panels(study,close,nonordinary,*,contracts_path):
    """Literal case-sensitive symbols only; preserve source absence and events.

    Source-day custody is verified before any values are consumed. Output is
    unranked daily reported volumes; the Registry owns the rolling ratio factor.
    """
    study=Path(study);data=require_complete_flow_capture(study)
    dates=pd.DatetimeIndex(data["plan"]["source_sessions"])
    calendar=xcals.get_calendar("XNYS",start=dates[0],end=dates[-1])
    if not dates.equals(calendar.sessions_in_range(dates[0],dates[-1])):
        raise ValueError("Complete actual XNYS source calendar required")
    if (not isinstance(close,pd.DataFrame) or close.columns.has_duplicates or close.index.has_duplicates
            or not dates.isin(close.index).all() or not nonordinary.index.equals(close.index)
            or not nonordinary.columns.equals(close.columns) or nonordinary.isna().any().any()
            or not all(pd.api.types.is_bool_dtype(d) for d in nonordinary.dtypes)):
        raise ValueError("Aligned unique known price/continuity contract required")
    codes=list(close.columns)
    if any(not s.endswith(".US") for s in codes):
        raise ValueError("Explicit US quote identifiers required")
    lookup={s:s[:-3] for s in codes}
    short=pd.DataFrame(np.nan,index=dates,columns=codes)
    total=short.copy();coverage=[];dependencies={}
    path=Path(contracts_path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=["trade_date","quote_symbol","source_symbol","short_raw","exempt_raw","total_raw","markets","source_sha256","continuity_admitted"])
        writer.writeheader()
        for record in data["results"]:
            day=pd.Timestamp(record["trade_date"])
            attempts=record["attempts"]
            raw_by_attempt=[]
            for receipt in attempts:
                stored=Path(receipt["storage_path"])
                if _sha(stored)!=receipt["storage_sha256"]:
                    raise ValueError("Compressed source-byte mismatch")
                with gzip.open(stored,"rb") as gz:
                    raw=gz.read(8*1024**2+1)
                if len(raw)!=receipt["bytes"] or hashlib.sha256(raw).hexdigest()!=receipt["raw_sha256"]:
                    raise ValueError("Original source-byte mismatch")
                dependencies[str(stored)]=receipt["storage_sha256"]
                raw_by_attempt.append(raw)
            if not record["admitted"]:
                coverage.append(dict(trade_date=record["trade_date"],source_admitted=False,exact_symbols=0,continuity_masked=0))
                continue
            receipt=attempts[-1]
            expected_url="https://cdn.finra.org/equity/regsho/daily/CNMSshvol"+record["trade_date"].replace("-","")+".txt"
            if not (receipt.get("admitted") and receipt["status"]==200 and receipt["complete"] and receipt["url"]==receipt["returned_url"]==expected_url):
                raise ValueError("Admitted original canonical source receipt required")
            parsed=parse_consolidated_daily(raw_by_attempt[-1],trade_date=record["trade_date"])
            if parsed["source_rows"]!=receipt["source_rows"] or parsed["available_at"]!=receipt["available_at"]:
                raise ValueError("Source admission receipt mismatch")
            source={r["symbol"]:r for r in parsed["rows"]}
            matched=masked=0
            for code,token in lookup.items():
                row=source.get(token)
                if row is None:
                    continue  # Never repair punctuation/renames or invent0.
                matched+=1
                continuity=not bool(nonordinary.at[day,code])
                masked+=not continuity
                writer.writerow(dict(trade_date=record["trade_date"],quote_symbol=code,source_symbol=token,
                    short_raw=row["short_volume"],exempt_raw=row["short_exempt_volume"],total_raw=row["total_volume"],
                    markets=row["markets"],source_sha256=receipt["raw_sha256"],continuity_admitted=continuity))
                if continuity:
                    short.at[day,code]=float(row["short_volume"])
                    total.at[day,code]=float(row["total_volume"])
            coverage.append(dict(trade_date=record["trade_date"],source_admitted=True,exact_symbols=matched,continuity_masked=int(masked)))
    return dict(panel=dict(close=close.reindex(dates),finra_short_volume=short,finra_total_volume=total),
                source_day_coverage=coverage,source_dependencies=dependencies,
                identity_model="literal_anchor_quote_token_not_certified_CUSIP_master")
