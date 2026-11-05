from copy import deepcopy
from datetime import datetime, timezone
import math
import pytest
from .factors import compute


def fixture():
    annual={'accession':'test','available_at':'2023-02-01T16:00:00+00:00','period_end':'2022-12-31',
            'annual_start':'2022-01-01','annual_start_conflict':False,'fields':{}}
    specs={'assets':(None,'2022-12-31',100),'previous_assets':(None,'2021-12-31',80),
        'cfo':('2022-01-01','2022-12-31',12),'income':('2022-01-01','2022-12-31',8),
        'capex':('2022-01-01','2022-12-31',15),'share_compensation':('2022-01-01','2022-12-31',14),
        'gross_profit':('2022-01-01','2022-12-31',30),'operating_income':('2022-01-01','2022-12-31',20),
        'previous_cfo':('2021-01-01','2021-12-31',9),'previous_income':('2021-01-01','2021-12-31',-4),
        'two_year_prior_cfo':('2020-01-01','2020-12-31',11),'two_year_prior_income':('2020-01-01','2020-12-31',7)}
    for k,(start,end,v) in specs.items(): annual['fields'][k]={'status':'AVAILABLE','start':start,'end':end,'value':str(v),'unit':'USD','source_rows':[{'accn':'test'}]}
    return annual


def now(): return datetime(2023,2,1,16,tzinfo=timezone.utc)


def test_negative_economics_and_worst_annual_profit_are_preserved():
    out=compute(fixture(),now())
    assert out==pytest.approx({'Q':.08,'I':-.25,'C':.03,'F':-.03,'S':-.02,'G':.3,'O':.2,'D':-.04})


def test_missing_capex_is_not_zero_and_does_not_remove_other_inputs():
    a=fixture();a['fields']['capex']={'status':'UNKNOWN'}
    assert compute(a,now())['F'] is None
    assert compute(a,now())['Q']==.08


def test_late_filing_cannot_leak_at_the_decision():
    a=fixture();a['available_at']='2023-02-01T16:00:01+00:00'
    assert all(v is None for v in compute(a,now()).values())
    with pytest.raises(ValueError):compute(fixture(),now().replace(tzinfo=None))


def test_comparative_period_mismatch_invalidates_durable_ratio():
    a=fixture();a['fields']['previous_income']['start']='2021-01-02'
    out=compute(a,now());assert out['D'] is None and out['C']==.03 and out['Q']==.08


def test_unit_scale_invariance_and_invalid_asset_denominators():
    a=fixture();b=deepcopy(a)
    for row in b['fields'].values():row['value']=str(float(row['value'])*1e6)
    assert compute(a,now())==pytest.approx(compute(b,now()))
    for v in ('0','-1','inf','nan'):
        b['fields']['assets']['value']=v;assert all(x is None for x in compute(b,now()).values())


def test_wrong_filing_or_units_are_not_mixed_into_new_ratios():
    a=fixture();a['fields']['share_compensation']['source_rows']=[{'accn':'other'}]
    a['fields']['gross_profit']['unit']='EUR'
    out=compute(a,now());assert out['S'] is None and out['G'] is None and out['Q']==.08
