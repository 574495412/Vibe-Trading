"""Synthetic Monday integration against native journals, never live account files."""
import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import pytest

from research.cross_market_promotion_20261104 import crypto_deadline_pipeline as pipeline
from research.cross_market_promotion_20261104.paper_ledger import digest
from research.cross_market_promotion_20261104.paper_store import Store


class Clock(datetime):
    current=datetime(2026,11,9,0,5,20,tzinfo=timezone.utc)
    @classmethod
    def now(cls,tz=None):return cls.current if tz is None else cls.current.astimezone(tz)


def setup(tmp_path,monkeypatch):
    Clock.current=datetime(2026,11,9,0,5,20,tzinfo=timezone.utc)
    monkeypatch.setattr(pipeline,'utc_now',lambda:Clock.current)
    monkeypatch.setattr(pipeline.candidates,'datetime',Clock)
    monkeypatch.setattr(pipeline.controls,'datetime',Clock)
    reg=pipeline.read(pipeline.ROOT/'validation_policy_v1.json');comparison=copy.deepcopy(pipeline.read(pipeline.ROOT/'benchmark_policy_v1.json'))
    account=next(a for a in reg['accounts'] if a['market']=='CRYPTO')
    parent=pipeline.candidates.account_policy(reg,account);parent['registered_at']=reg['registered_at']
    comparison['parent_policy_sha256'][account['id']]=digest(parent)
    root=tmp_path/'accounts'
    with Store(root/account['id'],parent):pass
    for definition in comparison['controls']:
        if definition['parent_account']!=account['id']:continue
        policy=pipeline.controls.control_policy(parent,definition,comparison,reg['registered_at'])
        with Store(root/definition['id'],policy):pass
    source=tmp_path/'synthetic_forecast.json';source.write_text(json.dumps({
        'evidence_type':'SYNTHETIC_TEST_ONLY','scheduled_time_utc':'2026-11-09T00:05:00Z','forecast_deadline_utc':'2026-11-09T00:06:00Z'}))
    bars={s:{f'2026-11-{day:02d}':{'open':price,'high':price,'low':price,'close':price,'volume':'100000'}
             for day in range(3,9)} for s,price in [('BTCUSDT','100'),('ETHUSDT','10')]}
    bundle={'market':'CRYPTO','path':str(source),'source_sha256':pipeline.sha(source),'known_at':'2026-11-09T00:05:15Z',
            'day':'2026-11-08','close_at':'2026-11-08T23:59:59.999Z','bars':bars,'actions':{},
            'weights':{'BTCUSDT':'.4','ETHUSDT':'0'},'execute_at':'2026-11-11T00:00:00Z','expires_at':'2026-11-11T23:59:59.999Z',
            'forecast_sealed':True,'monthend':False,
            'rules':{s:{'step':'.0001','min_qty':'.0001','max_qty':'1000','min_notional':'5'} for s in bars}}
    return root,reg,comparison,bundle


def journal(root):
    result={}
    for folder in root.iterdir():
        with Store(folder) as store:
            result[folder.name]={'head':store.ledger.head,'targets':[e for e in store.ledger.events if e['kind']=='target'],
                                 'fills':len(store.ledger.fills),'orders':len(store.ledger.book.orders)}
    return result


def test_priority_path_seals_candidate_and_both_controls_and_is_idempotent(tmp_path,monkeypatch):
    root,reg,comparison,bundle=setup(tmp_path,monkeypatch)
    def unrelated():raise AssertionError('Unrelated market must not run in priority path')
    monkeypatch.setitem(pipeline.candidates.LOADERS,'US',unrelated);monkeypatch.setitem(pipeline.candidates.LOADERS,'HK',unrelated)
    old=pipeline.candidates.LOADERS['CRYPTO']
    result=pipeline.advance(root,reg,comparison,bundle)
    assert result['status']=='NATIVE_CRYPTO_CONSUMERS_COMPLETED'
    assert [r['account'] for r in result['accounts']]==['crypto_btceth28_validation_v1','crypto_equal_gross_control_v1','crypto_fixed80_control_v1']
    first=journal(root)
    assert all(len(r['targets'])==1 and r['fills']==0 for r in first.values())
    assert [first[k]['orders'] for k in ['crypto_btceth28_validation_v1','crypto_equal_gross_control_v1','crypto_fixed80_control_v1']]==[1,2,2]
    assert pipeline.candidates.LOADERS['CRYPTO'] is old
    assert pipeline.advance(root,reg,comparison,bundle)['status']=='NATIVE_CRYPTO_CONSUMERS_COMPLETED'
    assert journal(root)==first


def test_unscheduled_and_expired_sources_cannot_add_orders(tmp_path,monkeypatch):
    root,reg,comparison,bundle=setup(tmp_path,monkeypatch);before=journal(root)
    assert pipeline.advance(root,reg,comparison,{**bundle,'forecast_sealed':False})['status']=='SKIPPED_NOT_A_SEALED_FORECAST'
    Clock.current=datetime(2026,11,9,0,6,1,tzinfo=timezone.utc)
    assert pipeline.advance(root,reg,comparison,bundle)['status']=='SKIPPED_OUTSIDE_REGISTERED_FORMATION_WINDOW'
    assert journal(root)==before


def test_late_control_fails_without_backfilling_or_undoing_candidate(tmp_path,monkeypatch):
    root,reg,comparison,bundle=setup(tmp_path,monkeypatch);original=pipeline.controls.process
    old_loader=pipeline.candidates.LOADERS['CRYPTO']
    def delayed(*args):
        Clock.current=datetime(2026,11,9,0,6,1,tzinfo=timezone.utc)
        return original(*args)
    monkeypatch.setattr(pipeline.controls,'process',delayed)
    result=pipeline.advance(root,reg,comparison,bundle)
    assert result['status']=='NATIVE_CRYPTO_CONSUMER_ERROR' and 'quantity-freeze' in result['error']
    saved=journal(root)
    assert len(saved['crypto_btceth28_validation_v1']['targets'])==1
    assert not saved['crypto_equal_gross_control_v1']['targets'] and not saved['crypto_fixed80_control_v1']['targets']
    assert pipeline.candidates.LOADERS['CRYPTO'] is old_loader


def test_changed_source_cannot_start_any_consumer(tmp_path,monkeypatch):
    root,reg,comparison,bundle=setup(tmp_path,monkeypatch);before=journal(root)
    Path(bundle['path']).write_text('{}')
    with pytest.raises(ValueError,match='hash'):pipeline.advance(root,reg,comparison,bundle)
    assert journal(root)==before
