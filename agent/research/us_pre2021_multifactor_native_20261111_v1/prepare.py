"""Existing full candidate via Registry/factor_analysis, using current cached inputs."""
from pathlib import Path
from copy import deepcopy
import importlib.util
import json
import numpy as np
import pandas as pd
import exchange_calendars as xcals
import yaml
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool
from common import HERE,ROOT,STUDIES,read,save,sha
from cached_filings import prepare as prepare_filings


def main():
    protocol=read(HERE/'protocol.json')
    for p,d in {**protocol['frozen_input_hashes'],**protocol['owner_hashes']}.items():assert sha(p)==d,p
    out=HERE/'runtime/inputs_v1';out.mkdir(parents=True,exist_ok=False)
    members=read(STUDIES/'us_pre2021_universe_inputs_20261111_v1/members.json')['rows']
    source=STUDIES/'us_pre2021_return_panel_20261111_v1/runtime/published_adjusted_close_candidates.csv'
    close=pd.read_csv(source,index_col=0,parse_dates=True)
    assert list(close)==[r['symbol']+'.US' for r in members]
    for s,day in [('CARR.US','2020-04-03'),('OTIS.US','2020-04-03'),('VNT.US','2020-10-09')]:close.loc[close.index<day,s]=np.nan
    cal=xcals.get_calendar('XNYS')
    schedule=cal.schedule.loc['2019-01-02':'2023-01-10']
    decisions=pd.DatetimeIndex([d for d in cal.sessions_in_range('2020-12-31','2022-11-30') if cal.next_session(d).month!=d.month])
    ends=list(decisions[1:])+[pd.Timestamp('2022-12-30')]
    manifest,filing_sources=prepare_filings(schedule,decisions,members,out/'cached_filing_inputs.json')
    legacy=STUDIES/'early_corporate_actions_native_20261111_v1/legacy_filing_inputs.py'
    spec=importlib.util.spec_from_file_location('fixed_legacy_inputs',legacy);helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    spy_path=STUDIES/'source_strategy_rd_20261106_v1/inputs/SPY.US.csv'
    spy=pd.read_csv(spy_path,index_col=0,parse_dates=True).total_return
    book=read(STUDIES/'us_pre2021_terminal_events_20261111_v1/event_book.json')['events']
    terminal=[e for e in book if e['symbol'] not in ['COG','LB','FBHS']]
    active=pd.DataFrame(True,index=close.index,columns=close.columns)
    for event in terminal:active.loc[active.index>=event['first_missing_session'],event['symbol']+'.US']=False
    labels=pd.DataFrame(np.nan,index=decisions,columns=close.columns)
    censor=[]
    for date,end in zip(decisions,ends,strict=True):
        chunk=close.loc[date:end]
        complete=chunk.notna().all() & active.loc[date]
        labels.loc[date]=(close.loc[end]/close.loc[date]-1).where(complete)
        for event in terminal:
            if date<pd.Timestamp(event['first_missing_session'])<=end:
                key=event['symbol']+'.US';labels.at[date,key]=np.nan
                censor.append(dict(symbol=key,decision=str(date.date()),end=str(end.date()),event=event['category']))
    registry=Registry()
    def raw(prices):
        valid=prices.notna().rolling(253,min_periods=253).sum().eq(253)&active
        m=registry.compute('core_momentum_252_21',dict(close=prices,cash_dividend=prices*0,split_ratio=prices*0+1)).where(valid)
        a=registry.compute('core_momentum_acceleration_231_21',dict(close=prices)).where(valid)
        return m,a
    original_m,original_a=raw(close)
    scores_by_policy={};receipts=[];panels={}
    for history in protocol['history_policies']:
        prices=close.copy();m,a=original_m.copy(),original_a.copy()
        if history=='security_epoch_reset':
            for s,day in [('VTRS.US','2020-11-17'),('APA.US','2021-03-02')]:prices.loc[prices.index<day,s]=np.nan
            m,a=raw(prices)
            for target,baseline in [(m,original_m),(a,original_a)]:target.loc[target.index<'2021-03-02','APA.US']=baseline.loc[baseline.index<'2021-03-02','APA.US']
        m=m.reindex(decisions);a=a.reindex(decisions)
        f=registry.compute('core_filing_response_excess_return',helper.window_panels(close,spy,m,manifest)).where(m.notna())
        ranks={k:v.rank(axis=1,pct=True) for k,v in dict(momentum=m,acceleration=a,filing=f).items()}
        price=(2*ranks['momentum']+ranks['acceleration'])/3
        combined=combine_factors(dict(price=price,filing=ranks['filing']),method='equal',standardize=False).composite
        scores=dict(momentum=ranks['momentum'],acceleration=price,combined=combined)
        # Explicit fallback parity: this was the original combination rule.
        expected=(price+ranks['filing'])/2
        expected=expected.where(ranks['filing'].notna(),price)
        pd.testing.assert_frame_equal(combined,expected,check_names=False)
        panels[history]=dict(scores=scores,components=dict(raw_momentum=m,raw_acceleration=a,raw_filing=f))
        scores_by_policy[history]=scores
        root=out/history;root.mkdir()
        for name,frame in {**scores,**panels[history]['components']}.items():frame.to_csv(root/(name+'.csv'))
        for split,selected in dict(all=pd.Series(True,index=decisions),train=pd.Series(ends,index=decisions).lt('2022-01-01'),replay=pd.Series(decisions>='2022-01-01',index=decisions)).items():
            folder=root/'diagnostics'/split;folder.mkdir(parents=True)
            returns=folder/'returns.csv';labels.loc[selected].to_csv(returns)
            for name,frame in {**scores,**panels[history]['components']}.items():
                path=folder/(name+'.csv');frame.where(labels.notna()).loc[selected].to_csv(path)
                result=json.loads(FactorAnalysisTool().execute(factor_csv=str(path),return_csv=str(returns),output_dir=str(folder/'artifacts'/name),n_groups=5))
                assert result['status']=='ok',result
                receipts.append(dict(history=history,split=split,factor=name,result=result,factor_csv=str(path),return_csv=str(returns)))
                save(out/'factor_receipts.json',receipts)
    # Preparation for actual native accounts: reuse frozen policy/configuration.
    previous=read(STUDIES/'early_corporate_actions_followup_20261111_v1/summary.json')
    prepared=read(previous['frozen_inputs'])['markets']['US']
    cfg=read(prepared['base_config'])
    remap={'ELV':'ANTM','BALL':'BLL','META':'FB','GEN':'NLOK','WTW':'WLTW','CTRA':'COG','BBWI':'LB','FBIN':'FBHS','PARA':'VIAC'}
    actions=[]
    for old in cfg.get('us_corporate_actions',[]):
        item=deepcopy(old);s=item['symbol'].removesuffix('.US');item['symbol']=remap.get(s,s)+'.US'
        actions.append(item)
    # Known1:1 sourced successors already validated in the owning native engine.
    for parent in ['HFC','DISCA','DISCK']:
        original=read(STUDIES/'us_one_to_one_successor_native_20261111_v1/runtime/inputs_v1'/parent/'base_config.json')
        events=[e for e in original['us_corporate_actions'] if e['symbol']==parent+'.US']
        assert len(events)==1
        actions=[e for e in actions if not(e['symbol']==parent+'.US' and e['date']==events[0]['date'])]+events
    for event in terminal:
        symbol=event['symbol']+'.US';day=event['first_missing_session']
        if not any(e['symbol']==symbol and e['date']==day for e in actions):
            actions.append(dict(symbol=symbol,date=day,kind='unsupported',reason='Original2020 member terminal event; resolve only if actually held',source=event['source']))
    bridge=read(STUDIES/'us_pre2021_return_panel_20261111_v1/ir_native_input_review.json')['bridge_path']
    quotes={r['symbol']:pd.read_csv(r['path'],index_col=0,parse_dates=True) for r in yaml.safe_load(Path(bridge).read_text())['sources']}
    roles=read(STUDIES/'us_pre2021_terminal_events_20261111_v1/cohort_extension.json')['source_roles']
    for r in roles:
        if r['provider_symbol'] in ['DINO','WBD','VSCO','MBC']:
            quotes[r['provider_symbol']+'.US']=pd.read_csv(r['source_path'],index_col=0,parse_dates=True)
    # Preserve existing execution children used by the already sourced catalog.
    old_bridge=yaml.safe_load(Path(prepared['bridge']).read_text())['sources']
    for r in old_bridge:
        if r['symbol'] not in quotes and r['symbol']!='SPY.US':
            quotes[r['symbol']]=pd.read_csv(r['path'],index_col=0,parse_dates=True)
    spy_quotes=read(STUDIES/'factor_etf_combinations_20261105_v1/data.json')['prices']['SPY']
    q=pd.DataFrame.from_dict(spy_quotes,orient='index').astype(float);q.index=pd.to_datetime(q.index);quotes['SPY.US']=q.sort_index()
    account=HERE/'runtime/inputs_account';account.mkdir()
    save(account/'protocol.json',protocol)
    scores=scores_by_policy['disclosed_predecessor'];entries=[]
    fields=['score_monthly_'+p for p in protocol['markets']['US']['policies']]+['decision_monthly']
    for symbol,frame in quotes.items():
        f=frame.loc['2020-12-31':'2022-12-30',['open','high','low','close','volume']].copy()
        for policy in protocol['markets']['US']['policies']:
            f['score_monthly_'+policy]=(1. if symbol=='SPY.US' else np.nan) if policy=='benchmark' else scores[policy][symbol].reindex(f.index) if symbol in scores[policy] else np.nan
        f['decision_monthly']=f.index.isin(decisions).astype(int)
        path=account/(symbol+'.csv');f.to_csv(path,index_label='date')
        entries.append(dict(symbol=symbol,type='csv',path=str(path),columns={k:k for k in fields}))
    cfg.update(codes=[r['symbol'] for r in entries],us_corporate_actions=actions,us_sourced_stock_successor_contract=True,
        start_date='2020-12-31',evaluation_start_date='2021-01-04',end_date='2022-12-30')
    save(account/'base_config.json',cfg)
    new_bridge=account/'bridge.yaml';new_bridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False))
    hashes={**filing_sources,**protocol['frozen_input_hashes'],**protocol['owner_hashes'],str(legacy):sha(legacy),str(spy_path):sha(spy_path)}
    info=dict(bridge=str(new_bridge),bridge_sha256=sha(new_bridge),base_config=str(account/'base_config.json'),base_config_sha256=sha(account/'base_config.json'),
        input_hashes={r['path']:sha(r['path']) for r in entries},calendars=dict(monthly=dict(decisions=[str(d.date()) for d in decisions],executions=[str(cal.next_session(d).date()) for d in decisions])))
    save(account/'prepared.json',dict(protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=hashes,markets=dict(US=info)))
    save(account/'factor_receipts.json',receipts)
    save(HERE/'screen_summary.json',dict(factor_analysis_calls=len(receipts),results=receipts,original_members=505,decisions=24,
        source_conditioned_reference=True,network_requests=0,terminal_label_censors=censor,missing_label_cells=int(labels.isna().sum().sum()),
        filing_windows=sum(len(v) for v in manifest.values()),account_prepared=str(account/'prepared.json'),actual_native_accounts=0,production_eligible=False))
    print('FULL_NATIVE_DIAGNOSTICS',len(receipts),'calls; full3-factor candidate,505 members;8 native accounts prepared',flush=True)


if __name__=='__main__':main()
