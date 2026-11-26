from copy import deepcopy
import pytest
from dividend_contract import exclude_cash_dividends


def example():
    return dict(us_cash_account=True,initial_cash=10000,us_corporate_actions=[
        dict(kind='dividend',amount=1,date='2024-01-01',source='cash-fixture'),
        dict(kind='split',ratio=3,date='2024-02-01',source='stock-dividend-fixture'),
        dict(kind='distribution',child='B.US',ratio=.25,date='2024-03-01',source='spinoff-fixture'),
        dict(kind='merger',amount=25,date='2024-04-01',source='cash-principal-fixture'),
        dict(kind='unsupported',date='2024-05-01',source='unknown-fixture')])


def test_remove_only_cash_dividends_and_preserve_original_evidence():
    cfg=example();before=deepcopy(cfg);out=exclude_cash_dividends(cfg)
    assert cfg==before and out['us_corporate_actions']==cfg['us_corporate_actions'][1:]
    assert out['initial_cash']==10000
    assert out['research_account_return_basis']=='net_price_return_excluding_all_cash_dividends'


@pytest.mark.parametrize('change',['HK','already_converted','noncash_mode'])
def test_incompatible_contracts_reject(change):
    cfg=example()
    if change=='HK':cfg['hk_cash_account']=True
    if change=='already_converted':cfg['research_account_return_basis']='net_price_return_excluding_all_cash_dividends'
    if change=='noncash_mode':cfg['us_cash_account']=False
    with pytest.raises(ValueError):exclude_cash_dividends(cfg)
