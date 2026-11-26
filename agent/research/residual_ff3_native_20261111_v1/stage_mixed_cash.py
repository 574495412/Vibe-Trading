"""Source amendment only: known fixed WRK cash, retained unknown payment."""
import pandas as pd
import sys
from common import HERE,ROOT,read,save,sha
sys.path.insert(0,str(ROOT/'agent'))
from backtest.engines.global_equity import GlobalEquityEngine

def main():
    old=HERE/'runtime/inputs_v5';new=HERE/'runtime/inputs_v6';assert not new.exists();meta=read(old/'prepared.json');cfg=read(meta['markets']['US']['base_config']);captured=read(HERE/'wrk_sources.json');document=captured['document'];terms=read(HERE/'runtime/wrk_sources_v3/terms_receipt.json');wire=read(HERE/'runtime/wrk_sources_v3/wire_receipt.json');hashes={}
    for r in [document,terms,wire]:assert r['status']==200 and sha(r['path'])==r['sha256'];hashes[r['path']]=r['sha256']
    assert sha(captured['index_path'])==captured['index_sha256'];hashes[captured['index_path']]=captured['index_sha256']
    text=terms['text'];i=text.index('$5.00 per share in cash');assert 'one validly issued, fully paid and non-assessable Smurfit WestRock Share' in text[i:i+400]
    assert len(terms['index_matches'])==1 and terms['index_matches'][0]['acceptanceDateTime']=='2024-05-14T20:50:19.000Z'
    assert 'Jul 8, 2024 6:30am EDT' in wire['text'] and 'following the completion' in wire['text'] and 'July 5, 2024' in wire['text']
    announced=pd.Timestamp('2024-07-08 06:30',tz='America/New_York');known=announced+pd.Timedelta(hours=1);assert known<pd.Timestamp('2024-07-08 09:30',tz='America/New_York')
    prior,=[e for e in cfg['us_corporate_actions'] if e['symbol']=='WRK.US' and e['kind']=='merger'];assert prior['amount']==5 and prior['child']=='SW.US' and prior['ratio']==1 and prior['date']=='2024-07-08' and prior['legal_date']=='2024-07-05'
    event=dict(prior,source=document['url'],us_known_mixed_merger_cash_contract=True,
        completion_source=document['url'],cash_amount_source=terms['url'],stock_entitlement_source=terms['url'],
        last_trade_date='2024-07-05',cash_entitlement_id='WRK.US-2024-07-05-fixed-cash',cash_currency='USD',
        pay_date=None,payment_status='unconfirmed',completion_confirmed=True,
        stock_delivery_model='effective_session_then_native_liquidation',broker_delivery_certified=False,
        completion_available_at=known.tz_convert('UTC').isoformat(),availability_source=wire['url'],
        availability_model='Original issuer-authored BusinessWire release on Nasdaq dated July8 06:30EDT +1h. SEC completion8-K acceptance is later and only corroborates legal terms. Current-vintage publication clock is conditional, not historical dissemination certification.',
        original_cash_terms_accepted_at=terms['index_matches'][0]['acceptanceDateTime'])
    cfg['us_corporate_actions']=[event if e is prior else e for e in cfg['us_corporate_actions']]
    GlobalEquityEngine(cfg,market='us')
    strict=dict(event,completion_available_at=(pd.Timestamp(captured['filing']['acceptanceDateTime'])+pd.Timedelta(hours=1)).isoformat());strict_cfg=dict(cfg,us_corporate_actions=[strict])
    try:GlobalEquityEngine(strict_cfg,market='us')
    except ValueError as exc:assert 'earlier session-open order' in str(exc);rejection=str(exc)
    else:raise AssertionError('Late SEC completion clock admitted at earlier open')
    before=read(HERE/'runtime/owner_sources/before_mixed_extension/manifest.json');transitions=[]
    archived=read(HERE/'runtime/preflight_v2/batch_manifest.json')['source_hashes']
    for p,h in list(meta['source_and_input_hashes'].items()):
        if sha(p)==h:continue
        if p not in before:
            from pathlib import Path
            archive=HERE/'runtime/preflight_v2/owner_sources'/Path(p).relative_to(ROOT)
            assert archived.get(p)==h and sha(archive)==h,p
            before[p]=dict(archive=str(archive),sha256=h)
        assert before[p]['sha256']==h and sha(before[p]['archive'])==h,p
        transitions.append(dict(owner=p,old_sha256=h,old_archive=before[p]['archive'],current_sha256=sha(p)))
        meta['source_and_input_hashes'][before[p]['archive']]=h;meta['source_and_input_hashes'][p]=sha(p)
    # Audit-only code changes are also versioned; old preflight auditor bytes
    # already live in each batch archive and original verification is retained.
    amendment=HERE/'mixed_cash_amendment.json';save(amendment,dict(before=prior,after=event,strict_SEC_clock_rejection=rejection,source_transition=transitions,quotes_scores_universe_calendar_costs_unchanged=True,post_preflight_accounting_repair=True,payment_unknown_not_zeroed=True,primary_document_hashes=hashes))
    for p in [HERE/'wrk_sources.json',HERE/'runtime/wrk_sources_v3/terms_receipt.json',HERE/'runtime/wrk_sources_v3/wire_receipt.json',HERE/'mixed_cash_amendment.json',HERE/'stage_mixed_cash.py',ROOT/'agent/backtest/engines/known_mixed_merger_cash.py',ROOT/'agent/backtest/engines/us_cash_account.py',ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:
        hashes[str(p)]=sha(p)
    meta['source_and_input_hashes'].update(hashes);config=new/'base_config.json';save(config,cfg);meta['markets']['US'].update(base_config=str(config),base_config_sha256=sha(config));save(new/'prepared.json',meta);save(new/'protocol.json',read(old/'protocol.json'));save(new/'factor_receipts.json',read(old/'factor_receipts.json'));print('WRK_FIXED_CASH_LOCKED_NO_ASSUMED_PAYMENT',flush=True)

if __name__=='__main__':main()
