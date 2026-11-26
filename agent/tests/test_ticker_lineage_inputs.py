"""Same-share lineage must not consume the wrong ticker interval or invent bars."""
from copy import deepcopy
import hashlib

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.ticker_lineage_inputs import compose_ticker_lineage


def sources(tmp_path):
    dates = pd.DatetimeIndex(["2022-06-06", "2022-06-07", "2022-06-08", "2022-06-09", "2022-06-10"])
    rows = pd.DataFrame(dict(open=np.arange(5)+100.,high=np.arange(5)+102.,low=np.arange(5)+99.,
                             close=np.arange(5)+101.,volume=np.arange(5)+1000.),index=dates)
    segments=[]
    for symbol,begin,end in (("FB.US","2022-06-06","2022-06-09"),("META.US","2022-06-09","2022-06-11")):
        # Foreign/predecessor rows outside the valid interval must not leak in.
        data=rows.copy()
        outside=(data.index<pd.Timestamp(begin))|(data.index>=pd.Timestamp(end))
        data.loc[outside,["open","high","low","close"]]*=10
        path=tmp_path/(symbol+".csv")
        data.to_csv(path,index_label="date")
        segments.append(dict(provider_symbol=symbol,valid_from=begin,valid_to=end,
            issuer_cik="0001326801",share_class="Class A common",quote_currency="USD",quantity_ratio=1,
            notice_known_at="2022-06-01T04:59:59Z",effective_open="2022-06-09T13:30:00Z",notice_source="issuer-release",
            source_path=str(path),source_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    return dates,rows,segments


def test_only_valid_ticker_intervals_are_used_without_price_or_volume_conversion(tmp_path):
    dates,expected,segments=sources(tmp_path)
    actual,evidence=compose_ticker_lineage("FB.US",segments,dates)
    pd.testing.assert_frame_equal(actual,expected,check_names=False)
    assert evidence["source_values_preserved"] and not evidence["quantity_or_cash_actions_applied"]
    assert [s["selected_rows"] for s in evidence["segments"]]==[3,2]


@pytest.mark.parametrize("field,value",[("issuer_cik","0000000001"),("share_class","Class B"),
                                      ("quote_currency","HKD"),("quantity_ratio",2),
                                      ("notice_known_at","2022-06-09T13:30:00Z"),
                                      ("notice_known_at","2022-06-08"),
                                      ("effective_open","2022-06-09T13:30:00.001Z"),
                                      ("effective_open","2022-06-10T13:30:00Z")])
def test_rejects_identity_conversion_and_unsupported_notice_clocks(tmp_path,field,value):
    dates,_,segments=sources(tmp_path)
    segments[1][field]=value
    with pytest.raises(ValueError):compose_ticker_lineage("FB.US",segments,dates)


def test_gap_duplicate_bad_ohlc_and_source_drift_fail_without_fill(tmp_path):
    dates,_,segments=sources(tmp_path)
    path=segments[1]["source_path"]
    frame=pd.read_csv(path,index_col=0)
    for broken in (frame.drop("2022-06-09"),pd.concat([frame,frame.iloc[[-1]]]),frame.assign(low=10000.)):
        data=deepcopy(segments)
        broken.to_csv(path,index_label="date")
        data[1]["source_sha256"]=hashlib.sha256(open(path,"rb").read()).hexdigest()
        with pytest.raises(ValueError):compose_ticker_lineage("FB.US",data,dates)
    with pytest.raises(ValueError,match="hash"):compose_ticker_lineage("FB.US",segments,dates)


def test_effective_boundary_requires_an_actual_supplied_market_session(tmp_path):
    dates,_,segments=sources(tmp_path)
    for part in segments:
        frame=pd.read_csv(part["source_path"],index_col=0,parse_dates=True)
        friday=frame.iloc[[0]].copy()
        friday.index=pd.DatetimeIndex(["2022-06-03"])
        pd.concat([friday,frame]).to_csv(part["source_path"],index_label="date")
        part["source_sha256"]=hashlib.sha256(open(part["source_path"],"rb").read()).hexdigest()
    dates=pd.DatetimeIndex([pd.Timestamp("2022-06-03"),*dates])
    segments[0]["valid_to"]="2022-06-05"
    segments[0]["valid_from"]="2022-06-03"
    segments[1]["valid_from"]="2022-06-05"
    segments[1]["effective_open"]="2022-06-05T13:30:00Z"
    segments[1]["notice_known_at"]="2022-06-01T04:59:59Z"
    with pytest.raises(ValueError,match="market-open session"):
        compose_ticker_lineage("FB.US",segments,dates)
