"""Small fixtures for economically meaningful next-open and dividend boundaries."""
import copy
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run

def fixture():
    idx=pd.to_datetime(['2018-12-31','2019-01-02','2019-01-31','2019-02-01','2019-02-28','2019-03-01'])
    cal=pd.DataFrame(index=idx)
    f=pd.DataFrame({'open':[10.,12.,13.,15.,15.,15.],'close':[10.,12.,13.,15.,15.,15.],
                    'dividend':[0.,0.,1.,0.,0.,0.],'valid':True},index=idx)
    p={'initial_cash_hkd':1000,'minimum_cost_hkd':0,'historical_account':['2019-01-01','2019-03-01'],
       'train':['2019-01-01','2019-03-01'],'validation':['2019-01-01','2019-03-01'],'retrospective_oos':['2019-01-01','2019-03-01'],
       'members':['A'],'benchmark':'A','gross_target':0.8,'top_n':1}
    return p,cal,{'A':f}

def test_prior_close_quantity_and_next_open():
    p,cal,frames=fixture();r=run.replay(p,cal,frames,{},'same_cohort_equal_weight_80pct',0)
    first=r['fills'][0]
    assert first['signal_date']=='2018-12-31' and first['date']=='2019-01-02'
    assert first['quantity']==80 and first['price']==12
    assert r['curve'][0]['cash']==40
    assert r['dividends'][0]['amount']==80
    assert r['curve'][1]['receivables']==80

def test_cash_scaling_uses_open_and_fees_without_borrowing():
    p,cal,frames=fixture();frames['A'].iloc[1,frames['A'].columns.get_loc('open')]=20
    r=run.replay(p,cal,frames,{},'same_cohort_equal_weight_80pct',50)
    assert r['fills'][0]['quantity']<50
    assert min(x['cash'] for x in r['curve'])>=-1e-8

def test_unknown_held_mark_blocks_account():
    p,cal,frames=fixture();frames['A'].iloc[2,frames['A'].columns.get_loc('valid')]=False
    with pytest.raises(ValueError,match='Unknown held mark'):
        run.replay(p,cal,frames,{},'same_cohort_equal_weight_80pct',30)

def test_small_sell_cannot_finance_minimum_fee_with_borrowing():
    p,cal,frames=fixture();p['minimum_cost_hkd']=15
    frames['A'].iloc[1,frames['A'].columns.get_loc('open')]=12.3125
    frames['A'].iloc[2,frames['A'].columns.get_loc('dividend')]=3.249
    r=run.replay(p,cal,frames,{},'same_cohort_equal_weight_80pct',0)
    assert r['curve'][0]['cash']==0
    assert any(x['reason']=='insufficient_cash_for_minimum_sell_fee' for x in r['unfilled'])
    assert not any(x['side']=='SELL' and x['date']=='2019-02-01' for x in r['fills'])

def test_capture_failure_records_unknown_and_never_freezes_stale_prices(tmp_path,monkeypatch):
    import json
    import observe
    def unavailable(output,end,*args):
        output.mkdir(parents=True)
        (output/'manifest.json').write_text(json.dumps({'symbols':[{'symbol':'0700.HK',
            'data_status':'unavailable','status':'unavailable','error':'HTTP 501 fixture'}]}))
    monkeypatch.setattr(observe.capture,'capture',unavailable)
    monkeypatch.setattr(observe.capture_tencent,'capture',unavailable)
    monkeypatch.setattr(sys,'argv',['observe.py','--output-root',str(tmp_path)])
    assert observe.main()==2
    errors=list(tmp_path.glob('*/observation_error.json'))
    assert len(errors)==1 and not list(tmp_path.glob('*/observation.json'))
    result=json.loads(errors[0].read_text())
    assert result['status']=='unknown_inputs' and result['latest_data_cutoff'] is None
    assert not result['orders_enabled'] and not result['paper_orders_enabled']
