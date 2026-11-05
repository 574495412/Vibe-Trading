import json
import hashlib
import pandas as pd
import pytest
from forward_prices import join_forward, checked_frame


def samples():
    dates=pd.bdate_range('2026-09-01', periods=25)
    current=pd.DataFrame({'open':100., 'high':101., 'low':99., 'close':100.,
                          'volume':1000., 'split':1.},index=dates)
    current.index.name='date'
    return current.iloc[:-1].copy(),current


def test_verified_append_preserves_prefix_and_rejects_price_conflict():
    prefix,current=samples()
    current.loc[current.index[-1],['open','close']]=100.5
    joined,checks=join_forward(prefix,current,current.index[-1])
    pd.testing.assert_frame_equal(joined.iloc[:-1],prefix.drop(columns='split'))
    assert joined.iloc[-1].close==100.5 and checks['new_yahoo_rows']==1
    current.loc[current.index[-2],'close']=100.02
    with pytest.raises(ValueError,match='disagreement'):
        join_forward(prefix,current,current.index[-1])


@pytest.mark.parametrize('issue',['stale','zero_volume','split','nonfinite'])
def test_failover_cannot_mask_bad_current_input(issue):
    prefix,current=samples();day=current.index[-1]
    if issue=='stale':current=current.iloc[:-1]
    if issue=='zero_volume':current.loc[day,'volume']=0
    if issue=='split':current.loc[day,'split']=2
    if issue=='nonfinite':current.loc[day,'high']=float('inf')
    with pytest.raises(ValueError):join_forward(prefix,current,day)


def test_manifest_hash_required(tmp_path):
    _,current=samples();path=tmp_path/'TEST.csv';current.to_csv(path)
    record={'symbol':'TEST','csv_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    assert len(checked_frame(tmp_path,record))==25
    with path.open('a') as f:f.write('\n')
    with pytest.raises(ValueError,match='manifest'):checked_frame(tmp_path,record)
