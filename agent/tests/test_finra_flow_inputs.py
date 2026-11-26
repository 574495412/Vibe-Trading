"""Complete-corpus gate, byte custody and literal symbol/unknown contracts."""

import gzip
import hashlib
import json

import pandas as pd
import pytest

from backtest.loaders.finra_flow_inputs import require_complete_flow_capture,flow_daily_panels
from backtest.loaders.finra_short_volume import HEADER,finra_available_at


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture(tmp_path):
    days=["2023-03-02","2023-03-03"]
    save(tmp_path/"protocol.json",dict(factor_ids=["core_neg_finra_short_ratio_21"]))
    save(tmp_path/"capture_plan.json",dict(source_sessions=days))
    save(tmp_path/"runtime/capture_process.json",dict(protocol_sha256=sha(tmp_path/"protocol.json"),
        plan_sha256=sha(tmp_path/"capture_plan.json"),owner_hashes={}))
    save(tmp_path/"runtime/capture_terminal.json",dict(status="complete",all_planned_days_attempted=True,completed=2,total=2))
    results=[]
    for day in days:
        stamp=day.replace("-","")
        raw=(HEADER+f"\n{stamp}|AAPL|0|0|100|Q\n{stamp}|BRK/B|100|0|200|Q,N\n2\n").encode()
        path=tmp_path/(stamp+".gz");path.write_bytes(gzip.compress(raw,mtime=0))
        url="https://cdn.finra.org/equity/regsho/daily/CNMSshvol"+stamp+".txt"
        r=dict(storage_path=str(path),storage_sha256=sha(path),raw_sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),
            admitted=True,status=200,complete=True,url=url,returned_url=url,source_rows=2,available_at=finra_available_at(day).isoformat())
        results.append(dict(trade_date=day,admitted=True,attempts=[r]))
    save(tmp_path/"runtime/capture_results.json",results)
    close=pd.DataFrame(100.,index=pd.DatetimeIndex(days),columns=["AAPL.US","BRK-B.US"])
    mask=close.eq(0)
    return close,mask


def test_same_file_zero_short_is_real_and_punctuation_is_not_repaired(tmp_path):
    close,mask=fixture(tmp_path)
    result=flow_daily_panels(tmp_path,close,mask,contracts_path=tmp_path/"contracts.csv")
    assert (result["panel"]["finra_short_volume"]["AAPL.US"]==0).all()
    assert (result["panel"]["finra_total_volume"]["AAPL.US"]==100).all()
    assert result["panel"]["finra_total_volume"]["BRK-B.US"].isna().all()


def test_continuity_event_keeps_native_input_unknown(tmp_path):
    close,mask=fixture(tmp_path);mask.iloc[1,0]=True
    result=flow_daily_panels(tmp_path,close,mask,contracts_path=tmp_path/"contracts.csv")
    assert pd.isna(result["panel"]["finra_short_volume"].iloc[1,0])
    assert result["source_day_coverage"][1]["continuity_masked"]==1


def test_progress_or_partial_terminal_is_not_complete_input(tmp_path):
    fixture(tmp_path)
    save(tmp_path/"runtime/capture_terminal.json",dict(status="running",all_planned_days_attempted=False,completed=2,total=2))
    with pytest.raises(ValueError,match="terminal"):
        require_complete_flow_capture(tmp_path)


def test_corrupted_archived_bytes_fail_instead_of_zero_filling(tmp_path):
    close,mask=fixture(tmp_path);(tmp_path/"20230302.gz").write_bytes(b"corrupted")
    with pytest.raises(ValueError,match="byte"):
        flow_daily_panels(tmp_path,close,mask,contracts_path=tmp_path/"contracts.csv")


def test_unknown_source_file_keeps_every_symbol_unknown(tmp_path):
    close,mask=fixture(tmp_path)
    records=json.loads((tmp_path/"runtime/capture_results.json").read_text());records[0]["admitted"]=False
    save(tmp_path/"runtime/capture_results.json",records)
    result=flow_daily_panels(tmp_path,close,mask,contracts_path=tmp_path/"contracts.csv")
    assert result["panel"]["finra_total_volume"].iloc[0].isna().all()
    assert not result["source_day_coverage"][0]["source_admitted"]
