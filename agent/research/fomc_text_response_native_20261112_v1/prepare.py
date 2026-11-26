"""Native text/window/Registry/diagnostic preparation; no account simulator."""
from copy import deepcopy
import csv
import json
from pathlib import Path
import re
import shutil

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import yaml

from common import HERE,ROOT,read,save,sha
from backtest.loaders.fomc_text import statement_text,expanding_statement_novelty,admitted_statement_windows
from backtest.loaders.macro_response_windows import prepared_response_endpoints
from src.quantlib.event_response_history import completed_response_moments
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def features(price,market,mask,events,decisions):
    cal=xcals.get_calendar('XNYS',start=price.index[0]-pd.Timedelta(days=7),end=price.index[-1]+pd.Timedelta(days=7))
    if not price.index.equals(cal.sessions_in_range(price.index[0],price.index[-1])):raise ValueError('Complete XNYS prices required')
    closes=cal.schedule.close.reindex(price.index);cutoffs=closes.reindex(decisions)
    manifest=admitted_statement_windows(events,closes,cutoffs)
    windows=manifest['windows'];ends=pd.DatetimeIndex([w['sessions'][-1] for w in windows])
    endpoints=prepared_response_endpoints(price,market,ends,[dict(decision=w['sessions'][-1],sessions=w['sessions']) for w in windows],event_mask=mask)
    registry=Registry();response=registry.compute('core_completed_window_excess_return',endpoints['panel'])
    moments=completed_response_moments(response,windows,cutoffs)
    m=moments['panel'];base=dict(close=price.reindex(decisions),event_complete_windows=m['complete_windows'])
    weighted=registry.compute('core_weighted_completed_response',dict(base,event_weighted_response_sum=m['weighted_sum'],event_weight_sum=m['weight_sum']))
    unweighted=registry.compute('core_weighted_completed_response',dict(base,event_weighted_response_sum=m['unweighted_sum'],event_weight_sum=m['complete_windows']))
    return dict(weighted=weighted,unweighted=unweighted,responses=response,moments=m,history=moments['history'],window_manifest=manifest)


def main():
    protocol=read(HERE/'protocol.json')
    for path,digest in protocol['inputs'].items():assert sha(path)==digest,path
    out=HERE/'runtime/inputs_recent';out.mkdir(exist_ok=False)
    old=read(HERE.parent/'macro_news_native_20261112_v1/fed_source_receipts.json')
    receipts=[r for r in old if r.get('classification')=='rate_statement']
    for r in read(HERE/'source_receipts.json'):
        assert r['status']==200 and sha(r['path'])==r['sha256']
        if 'monetary' not in Path(r['path']).name:continue
        stamp=re.search(r'monetary(\d{8})a',r['url'])[1]
        receipts.append(dict(r,published_at=pd.Timestamp(stamp+' 14:00',tz='America/New_York').isoformat()))
    documents=[]
    for r in sorted(receipts,key=lambda r:r['published_at']):
        assert r['status']==200 and sha(r['path'])==r['sha256']
        parsed=statement_text(Path(r['path']).read_bytes(),source_sha256=r['sha256'],published_at=r['published_at'])
        documents.append(dict(event_id=Path(r['path']).stem,published_at=r['published_at'],available_at=(pd.Timestamp(r['published_at'])+pd.Timedelta(hours=1)).isoformat(),source_url=r['url'],content_sha256=r['sha256'],source_path=r['path'],**parsed))
    docs=pd.DataFrame(documents);assert len(docs)==38 and docs.event_id.is_unique
    novelty=expanding_statement_novelty(docs);events=docs.merge(novelty.drop(columns='available_at'),on='event_id',validate='one_to_one')
    events.to_csv(out/'statement_events.csv',index=False)
    parent=HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history'
    item=deepcopy(read(parent/'prepared.json')['markets']['US'])
    for p,d in item['input_hashes'].items():assert sha(p)==d,p
    for p,k in [('bridge','bridge_sha256'),('base_config','base_config_sha256'),('budget_path','budget_sha256')]:assert sha(item[p])==item[k]
    price=panel(parent/'price.csv');mask=panel(parent/'nonordinary.csv').astype(bool)
    market=panel(HERE.parent/'source_strategy_rd_20261106_v1/inputs/SPY.US.csv').close.reindex(price.index)
    dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);codes=price.columns
    computed=features(price,market,mask,events,dates)
    computed['responses'].to_csv(out/'event_responses.csv')
    for key,value in computed['moments'].items():value.to_csv(out/(key+'.csv'))
    save(out/'window_manifest.json',computed['window_manifest']);save(out/'history_manifest.json',computed['history'])
    bridge=yaml.safe_load(Path(item['bridge']).read_text());baseline=pd.DataFrame(np.nan,index=dates,columns=codes)
    for source in bridge['sources']:
        if source['symbol'] in codes:baseline[source['symbol']]=panel(source['path']).score_monthly_baseline.reindex(dates)
    direct=computed['weighted'].where(baseline.notna());unweighted=computed['unweighted'].where(direct.notna())
    assert direct.notna().equals(unweighted.notna())
    for date in dates:
        known=direct.loc[date].dropna();assert len(known)>=10 and np.ptp(known.to_numpy())>1e-12
    rank=baseline.rank(axis=1,pct=True);blend=(.75*rank+.25*direct.rank(axis=1,pct=True)).where(direct.notna(),rank)
    assert blend.notna().equals(baseline.notna())
    scores=dict(baseline=baseline,text_response=direct,unweighted_response=unweighted,blend=blend)
    for key,value in scores.items():value.to_csv(out/(key+'.csv'))
    pivot=dates[21];prefix=docs[pd.to_datetime(docs.available_at,utc=True)<=pd.Timestamp(pivot).tz_localize('America/New_York')+pd.Timedelta(hours=16)]
    short_novelty=expanding_statement_novelty(prefix)
    pd.testing.assert_frame_equal(novelty.iloc[:len(prefix)],short_novelty,check_exact=True)
    changed=docs.copy();future=pd.to_datetime(changed.available_at,utc=True)>pd.Timestamp(pivot).tz_localize('America/New_York')+pd.Timedelta(hours=16)
    changed.loc[future,'text']='unprecedented future vocabulary changes cannot rewrite earlier weights'
    changed_novelty=expanding_statement_novelty(changed)
    pd.testing.assert_frame_equal(novelty.iloc[:len(prefix)],changed_novelty.iloc[:len(prefix)],check_exact=True)
    short_events=events.iloc[:len(prefix)];short=features(price.loc[:pivot],market.loc[:pivot],mask.loc[:pivot],short_events,dates[:22])
    changed_price=price.copy();changed_market=market.copy();changed_price.loc[price.index>pivot]*=13;changed_market.loc[market.index>pivot]*=7
    perturbed_events=docs.merge(changed_novelty.drop(columns='available_at'),on='event_id',validate='one_to_one')
    perturbed=features(changed_price,changed_market,mask,perturbed_events,dates[:22])
    for key in ['weighted','unweighted']:
        pd.testing.assert_frame_equal(computed[key].loc[:pivot],short[key],check_exact=True)
        pd.testing.assert_frame_equal(computed[key].loc[:pivot],perturbed[key],check_exact=True)
    target=price.shift(-21)/price-1;valid=price.notna()
    for lag in range(1,22):valid &= price.shift(-lag).notna() & ~mask.shift(-lag,fill_value=True)
    target=target.where(valid).reindex(dates)
    receipts=[]
    for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
        folder=out/'diagnostics'/split;folder.mkdir(parents=True);target.reindex(subset).to_csv(folder/'returns.csv')
        for key,value in scores.items():
            file=folder/(key+'.csv');value.reindex(subset).where(target.reindex(subset).notna()).to_csv(file)
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(file),return_csv=str(folder/'returns.csv'),output_dir=str(folder/key),n_groups=5));assert result['status']=='ok',result
            receipts.append(dict(split=split,factor=key,result=result))
    save(out/'factor_receipts.json',receipts)
    aliases=dict(text_response='fomc_text',unweighted_response='fomc_unweighted',blend='fomc_blend');entries=[]
    for old in bridge['sources']:
        new=deepcopy(old);symbol=old['symbol'];path=out/(symbol+'.csv');fields=['score_monthly_'+a for a in aliases.values()]
        with open(old['path'],newline='') as a,path.open('w',newline='') as b:
            reader=csv.DictReader(a);assert not set(fields)&set(reader.fieldnames);writer=csv.DictWriter(b,fieldnames=reader.fieldnames+fields);writer.writeheader()
            for row in reader:
                day=pd.Timestamp(row[reader.fieldnames[0]])
                for key,alias in aliases.items():
                    value=scores[key].at[day,symbol] if day in dates and symbol in codes else np.nan;row['score_monthly_'+alias]=repr(float(value)) if pd.notna(value) else ''
                writer.writerow(row)
        with open(old['path'],newline='') as a,path.open(newline='') as b:
            for before,after in zip(csv.DictReader(a),csv.DictReader(b),strict=True):assert all(after[k]==v for k,v in before.items())
        new['path']=str(path);new['columns'].update({field:field for field in fields});entries.append(new)
    (out/'data_bridge.yaml').write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False));shutil.copyfile(item['base_config'],out/'base_config.json')
    budget=pd.read_csv(item['budget_path'],float_precision='round_trip')
    for key in scores:budget[key]=budget.baseline
    budget.to_csv(out/'budget_schedule.csv',index=False)
    for field,name,key in [('bridge','data_bridge.yaml','bridge_sha256'),('base_config','base_config.json','base_config_sha256'),('budget_path','budget_schedule.csv','budget_sha256')]:item[field]=str(out/name);item[key]=sha(out/name)
    item['input_hashes']={e['path']:sha(e['path']) for e in entries};item['score_policy']='baseline'
    deps=dict(protocol['inputs'])
    for path in [HERE/'prepare.py',ROOT/'agent/backtest/loaders/fomc_text.py',ROOT/'agent/src/quantlib/event_response_history.py',ROOT/'agent/src/factors/zoo/core/weighted_completed_response.py',out/'statement_events.csv',out/'window_manifest.json']:
        deps[str(path)]=sha(path)
    save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=deps,markets={'US':item}));shutil.copyfile(HERE/'protocol.json',out/'protocol.json')
    corr=direct.corrwith(unweighted,axis=1,method='spearman').dropna()
    save(HERE/'screen_summary.json',dict(native_factor_analysis_calls=len(receipts),documents=len(docs),known_novelty=int(events.novelty.notna().sum()),completed_reaction_windows=len(computed['window_manifest']['windows']),min_known_stocks=int(direct.notna().sum(axis=1).min()),max_known_stocks=int(direct.notna().sum(axis=1).max()),mean_text_vs_unweighted_spearman=float(corr.mean()),near_duplicate_decisions=int(corr.abs().gt(.99).sum()),future_text_weights_prices_and_truncation_prefix_exact=True,all_previous_quote_strings_and_fields_preserved=True,weighted_and_unweighted_finite_masks_equal=True,blend_baseline_finite_masks_equal=True,all_adaptive_budgets_unchanged=True,goal_complete=False))
    print('PREPARED_FOMC_TEXT',len(docs),'documents;',len(receipts),'native diagnostics',flush=True)


if __name__=='__main__':main()
