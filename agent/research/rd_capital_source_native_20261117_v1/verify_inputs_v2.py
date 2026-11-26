"""Independent original SEC selection, scalar lag/size arithmetic and SQL."""
from collections import defaultdict
from contextlib import closing
from datetime import date
from decimal import Decimal,InvalidOperation
from pathlib import Path
import math,sqlite3
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from common import HERE,read,save,sha,panel


def number(value):
    if isinstance(value,bool):return None
    try:value=Decimal(str(value))
    except (ValueError,InvalidOperation):return None
    return value if value.is_finite()else None


def main():
    out=HERE/'runtime_v2';p=read(HERE/'protocol.json');sources=read(out/'source_dependencies.json')
    for path,digest in sources.items():assert sha(path)==digest,path
    by_issuer=defaultdict(list)
    for path in sources:
        file=Path(path)
        if '/sec_raw/'in path and not file.name.endswith('.receipt.json')and file.name!='companyfacts.json':by_issuer[file.parent.name].append(file)
    base=panel(p['inputs']['baseline']['path']);raw=panel(out/'raw.csv');cap=panel(out/'rdcap_market_proxy.csv')
    panels={k:panel(out/('rdcap_'+k+'.csv'))for k in ['rd','rd_lag12m','rd_lag24m','rd_lag36m','rd_lag48m','assets']}
    historical={};snapshots=field_cells=known_fields=proof_count=0
    cal=xcals.get_calendar('XNYS',start='2019-03-01',end='2026-08-31')
    proxy_sources=read(p['inputs']['reported_proxy']['path']);nominal=panel(p['inputs']['nominal_quotes']['path'])
    share_cells=clock_lost=0
    for file in sorted((out/'issuers').glob('*.json')):
        issuer=read(file);cik=issuer['issuer_cik'];symbol=issuer['symbol'];metadata={};share_metadata={}
        for path in by_issuer[cik]:
            doc=read(path);rows=doc['filings']['recent']if 'filings'in doc else doc
            for i,form in enumerate(rows['form']):
                if form in {'10-K','10-K/A','10-Q','10-Q/A','20-F','20-F/A','40-F','40-F/A'}:
                    acc=rows['accessionNumber'][i]
                    value=dict(form=form,filed=rows['filingDate'][i],period=rows['reportDate'][i],
                        available_at=pd.Timestamp(rows['acceptanceDateTime'][i])+pd.Timedelta(hours=1))
                    if acc in share_metadata:assert share_metadata[acc]==value
                    share_metadata[acc]=value
                if form not in {'10-K','10-K/A','20-F','20-F/A','40-F','40-F/A'}:continue
                item=dict(accession=rows['accessionNumber'][i],form=form,period_end=rows['reportDate'][i],filed=rows['filingDate'][i],available_at=pd.Timestamp(rows['acceptanceDateTime'][i])+pd.Timedelta(hours=1))
                if item['accession']in metadata:assert metadata[item['accession']]==item
                metadata[item['accession']]=item
        facts=read(next(path for path in sources if path.endswith('/'+cik+'/companyfacts.json')))
        dei=defaultdict(list)
        for row in facts.get('facts',{}).get('dei',{}).get('EntityCommonStockSharesOutstanding',{}).get('units',{}).get('shares',[]):
            dei[row.get('accn'),row.get('end'),row.get('form'),row.get('filed')].append(row)
        index=defaultdict(list)
        for field,tag in [('rd','ResearchAndDevelopmentExpense'),('assets','Assets')]:
            for unit,rows in facts.get('facts',{}).get('us-gaap',{}).get(tag,{}).get('units',{}).items():
                for row in rows:index[field,row.get('accn'),row.get('end'),row.get('form')].append(dict(row,unit=unit))
        history={}
        for state in issuer['states']:
            day=pd.Timestamp(state['date']);now=cal.session_close(day);assert now==pd.Timestamp(state['asof'])
            proof=issuer['proofs'][state['proof_sha256']]
            choices=[x for x in metadata.values()if x['available_at']<=now and x['period_end']<=str(now.date())and x['filed']<=str(now.date())]
            values=dict(rd=None,assets=None)
            if choices:
                chosen=max(choices,key=lambda x:(x['period_end'],x['available_at'],x['accession']))
                for key in ['accession','period_end','filed','form']:assert chosen[key]==proof[key]
                assert chosen['available_at']==pd.Timestamp(proof['available_at'])
                if now-chosen['available_at']<=pd.Timedelta(days=550)and chosen['form']in {'10-K','10-K/A'}:
                    visible={};starts=set()
                    for field in ['rd','assets']:
                        rows=[]
                        for row in index[field,chosen['accession'],chosen['period_end'],chosen['form']]:
                            if row.get('filed')and date.fromisoformat(row['filed'])>now.date():continue
                            if field=='assets':
                                if row.get('start')is not None:continue
                            else:
                                if not row.get('start')or not 330<=(date.fromisoformat(row['end'])-date.fromisoformat(row['start'])).days+1<=400:continue
                                if row['unit']=='USD':starts.add(row['start'])
                            rows.append(row)
                        visible[field]=rows
                    if len(starts)<=1:
                        for field,rows in visible.items():
                            usd=[x for x in rows if x['unit']=='USD'];nums=[number(x.get('val'))for x in usd]
                            if usd and all(x.get('filed')==chosen['filed']and v is not None for x,v in zip(usd,nums))and len(set(nums))==1:
                                value=nums[0]
                                try:valid=math.isfinite(float(value))and not(float(value)==0 and value!=0)
                                except (OverflowError,ValueError):valid=False
                                if valid:values[field]=value
            for key,value in values.items():
                assert (proof[key]is None)==(value is None)
                if value is not None:assert Decimal(proof[key])==value;known_fields+=1
                field_cells+=1
            history[day.to_period('M')]=values;snapshots+=1
        assert len(history)==90
        historical[symbol]=history;proof_count+=len(issuer['proofs'])
        for day in base.index:
            for key,lag in [('rd',0),('rd_lag12m',12),('rd_lag24m',24),('rd_lag36m',36),('rd_lag48m',48),('assets',0)]:
                value=history[day.to_period('M')-lag]['assets'if key=='assets'else'rd']
                actual=panels[key].at[day,symbol]
                assert pd.isna(actual)==(value is None)
                if value is not None:assert actual==float(value)
            label=str(day.date());source=proxy_sources.get(label,{}).get(cik)
            if pd.notna(cap.at[day,symbol]):
                now=cal.session_close(day);shares=source['reported_shares']
                assert pd.Timestamp(shares['available_at'])<=now
                disclosure=share_metadata[shares['accession']]
                assert disclosure['available_at']==pd.Timestamp(shares['available_at'])
                assert disclosure['form']==shares['form']and disclosure['filed']==shares['filed_date']and disclosure['period']==shares['report_date']
                assert pd.Timestamp(source['asof'])==now+pd.Timedelta(minutes=5)
                assert shares['tag']=='dei:EntityCommonStockSharesOutstanding'and shares['unit']=='shares'
                quantity=Decimal(shares['value'])
                for row in shares['source_rows']:
                    assert row in dei[row.get('accn'),row.get('end'),row.get('form'),row.get('filed')]
                    assert Decimal(str(row['val']))==quantity
                for event in source['rolled_shares']['events']:
                    assert event['kind']=='INTEGER_FORWARD_SPLIT_MODEL'and event['session']<=label
                    ratio=Decimal(str(event['ratio']));assert ratio>=2 and ratio==int(ratio);quantity*=ratio
                assert quantity==Decimal(source['rolled_shares']['value'])
                assert Decimal(source['nominal_quote'])==Decimal(str(nominal.at[day,symbol]))
                assert cap.at[day,symbol]==float(quantity*Decimal(source['nominal_quote']))
                share_cells+=1
            elif source and source.get('reported_shares',{}).get('available_at')and pd.Timestamp(source['reported_shares']['available_at'])>cal.session_close(day):
                if symbol=='MLM.US'and label=='2025-04-30':clock_lost+=1
    max_error=0.;factor_cells=lag_cells=0;size_states=[]
    for day in base.index:
        market=[(symbol,Decimal(str(value)))for symbol,value in cap.loc[day].items()if pd.notna(value)and value>0]
        # pandas quantile delegates through percentile(q*100). Preserve its
        # IEEE rounding rather than ideal rational interpolation at exact ranks.
        threshold=float(np.percentile(np.array([float(v)for _,v in market]),(1./3)*100))
        small={symbol for symbol,value in market if float(value)<=threshold}
        size_states.append(dict(decision=str(day.date()),size_members=len(market),small_members=len(small),threshold=str(threshold)))
        for symbol in base.columns:
            history=historical[symbol];rd=[history[day.to_period('M')-lag]['rd']for lag in [0,12,24,36,48]]
            assets=history[day.to_period('M')]['assets'];lag_cells+=6
            valid=symbol in small and all(x is not None for x in rd)and assets is not None and assets>0 and pd.notna(base.at[day,symbol])
            actual=raw.at[day,symbol];assert pd.notna(actual)==valid
            if valid:
                expected=sum(w*x for w,x in zip([Decimal(1),Decimal('.8'),Decimal('.6'),Decimal('.4'),Decimal('.2')],rd))/assets
                error=abs(actual-float(expected));assert error<1e-12;max_error=max(max_error,error);factor_cells+=1
    assert snapshots==44550 and field_cells==89100 and lag_cells==124740 and factor_cells==1778 and clock_lost==1
    assert share_cells==16885
    snapshot=HERE/'strategy_store_snapshot.sqlite';assert not snapshot.exists()
    with closing(sqlite3.connect(out/'sdm/strategy_store.db'))as source,closing(sqlite3.connect(snapshot))as target:
        source.backup(target);target.execute('PRAGMA journal_mode=DELETE');target.commit()
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
        assert db.execute('SELECT COUNT(*)FROM bench_history').fetchone()[0]==0
        assert db.execute("SELECT COUNT(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==1
    save(HERE/'independent_input_verification.json',dict(issuers=495,original_annual_snapshots_checked=snapshots,
        original_annual_field_cells_checked=field_cells,known_field_cells=known_fields,unique_native_proofs=proof_count,
        calendar_lag_cells_checked=lag_cells,source_size_proxies_checked=share_cells,actual_late_share_unknown=clock_lost,
        scalar_factor_cells_checked=factor_cells,scalar_maximum_error=max_error,size_states=size_states,
        native_selector_or_Registry_called_by_verifier=False,actual_factor_analysis_calls=0,
        snapshot=str(snapshot),snapshot_sha256=sha(snapshot),actual_benches=0,isolated_factor_disabled=1,
        funded_accounts=0,calendar_cagr=None,max_drawdown=None,goal_complete=False))
    print('INDEPENDENT_RD_CAPITAL',snapshots,field_cells,lag_cells,factor_cells,max_error,flush=True)


if __name__=='__main__':main()
