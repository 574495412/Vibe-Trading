from copy import deepcopy
import pytest
from admit_shw import admit_shw


def example():
    original=dict(initial_cash=10000,us_corporate_actions=[dict(symbol='A.US',date='2020-01-01',kind='split',ratio=2,source='existing'),
        dict(symbol='SHW.US',date='2021-04-01',kind='unsupported',vendor_price_factor=3.,reason='EARLY_VENDOR_PRICE_ADJUSTMENT_NOT_LEGAL_ENTITLEMENT')])
    proof=dict(symbol='SHW.US',ratio=3,announcement_date='2021-02-03',record_date='2021-03-23',distribution_date='2021-03-31',
               trading_basis_date='2021-04-01',available_at='2021-02-05T00:00:00-05:00',source='issuer-fixture')
    return original,proof


def test_only_one_event_changes_and_original_evidence_is_preserved():
    cfg,proof=example();snapshot=deepcopy(cfg);out=admit_shw(cfg,proof)
    assert cfg==snapshot and out['initial_cash']==cfg['initial_cash']
    assert out['us_corporate_actions'][0]==cfg['us_corporate_actions'][0]
    event=out['us_corporate_actions'][1]
    assert event['kind']=='split' and event['ratio']==3 and event['date']=='2021-04-01'
    assert not event['custody_delivery_certified'] and not event['historical_dissemination_certified']


@pytest.mark.parametrize('change',['duplicate','vendor_ratio','legal_ratio','late_clock','wrong_event'])
def test_inconsistent_evidence_or_duplicate_credit_rejected(change):
    cfg,proof=example()
    if change=='duplicate':cfg['us_corporate_actions'].append(dict(cfg['us_corporate_actions'][1]))
    if change=='vendor_ratio':cfg['us_corporate_actions'][1]['vendor_price_factor']=1.5
    if change=='legal_ratio':proof['ratio']=2
    if change=='late_clock':proof['available_at']='2021-04-02T00:00:00-04:00'
    if change=='wrong_event':cfg['us_corporate_actions'][1]['kind']='split'
    with pytest.raises(ValueError):admit_shw(cfg,proof)
