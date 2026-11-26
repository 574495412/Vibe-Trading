"""Native factor diagnostics on nonoverlapping phases and cached control inputs."""
from copy import deepcopy
from pathlib import Path
import json
import numpy as np
import pandas as pd
import yaml
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool
from common import HERE,ROOT,read,save,sha
from labels import labels_at_horizon,phase_dates


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    p=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for x in p['inputs'].values():assert sha(x['path'])==x['sha256'],x['path']
    registry=Registry();save(HERE/'registry_metadata.json',{f:registry.get(f).meta for f in p['factor_ids']})
    receipts=[];route_records=[]
    for cohort,rules in p['cohorts'].items():
        source=Path(p['inputs'][cohort+'_prepared']['path']);original=read(source);item=deepcopy(original['markets']['US'])
        deps={}
        for path,h in original['source_and_input_hashes'].items():
            target=Path(path)
            if sha(target)!=h:
                archive=HERE/'runtime/owner_before'/target.name
                assert archive.exists() and sha(archive)==h,('Unresolved historical version',path)
                route_records.append(dict(original_path=path,archived_path=str(archive),sha256=h));target=archive
            deps[str(target)]=h
        for path,h in item['input_hashes'].items():assert sha(path)==h,path
        out=HERE/'runtime'/f'inputs_{cohort}';out.mkdir(parents=True,exist_ok=False)
        one=panel(p['inputs'][cohort+'_diagnostics/all/returns']['path'])
        dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions']);assert one.index.equals(dates) and len(one.columns)==505
        ends=pd.Series(list(dates[1:])+[pd.Timestamp(rules['end'])],index=dates)
        raw={n:panel(p['inputs'][cohort+'_'+n]['path']) for n in ['raw_momentum','raw_acceleration','raw_filing']}
        full=panel(p['inputs'][cohort+'_combined']['path']);price=panel(p['inputs'][cohort+'_acceleration']['path'])
        full=full.reindex(index=dates,columns=one.columns)
        scores={**raw,'price':price,'full':full,'full_filing_known':full.where(raw['raw_filing'].notna())}
        for name in scores:
            scores[name]=scores[name].reindex(index=dates,columns=one.columns).where(full.notna())
        original_monthly_parity=[]
        for horizon in p['horizons_calendar_months']:
            labels,mature=labels_at_horizon(one,ends,horizon)
            dest=out/'labels'/f'months_{horizon}';dest.mkdir(parents=True)
            labels.to_csv(dest/'returns.csv');mature.to_csv(dest/'label_ends.csv')
            if horizon==1:pd.testing.assert_frame_equal(labels,one,check_exact=True)
            clock=[]
            for phase in range(horizon):
                selected=phase_dates(labels.index,mature,horizon,phase)
                folder=out/'diagnostics'/f'h{horizon}_phase{phase}';folder.mkdir(parents=True)
                labels.loc[selected].to_csv(folder/'returns.csv')
                for date in selected:clock.append(dict(phase=phase,decision=str(date.date()),label_end=str(mature.loc[date].date())))
                for name,score in scores.items():
                    frame=score.reindex(selected).where(labels.loc[selected].notna());frame.to_csv(folder/(name+'.csv'))
                    result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv'),output_dir=str(folder/'artifacts'/name),n_groups=5))
                    assert result['status']=='ok',result
                    receipts.append(dict(cohort=cohort,horizon=horizon,phase=phase,score=name,result=result,factor_csv=str(folder/(name+'.csv')),return_csv=str(folder/'returns.csv'),clock=[c for c in clock if c['phase']==phase]))
                    if horizon==1 and name!='full_filing_known':
                        old_name={'price':'acceleration','full':'combined'}.get(name,name)
                        old_folder=Path(p['inputs'][cohort+'_diagnostics/all/returns']['path']).parent/'artifacts'/old_name
                        before=pd.read_csv(old_folder/'ic_series.csv',index_col=0)
                        after=pd.read_csv(folder/'artifacts'/name/'ic_series.csv',index_col=0)
                        pd.testing.assert_frame_equal(after,before,check_exact=False,atol=1e-12,rtol=0)
                        before_g=pd.read_csv(old_folder/'group_equity.csv',index_col=0);after_g=pd.read_csv(folder/'artifacts'/name/'group_equity.csv',index_col=0)
                        pd.testing.assert_frame_equal(after_g,before_g,check_exact=False,atol=1e-12,rtol=0)
                        original_monthly_parity.append(dict(score=name,original=str(old_folder),IC_and_group_curve_max_tolerance=1e-12))
            save(dest/'phase_clock.json',clock)
        save(out/'original_one_month_parity.json',original_monthly_parity)
        # Existing staged quote rows already carry score_monthly_full. Reuse
        # their exact bytes; no raw data or score columns are rewritten.
        save(out/'prepared.json',dict(cohort=cohort,protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes={**deps,**{x['path']:x['sha256'] for x in p['inputs'].values()}},markets={'US':item}))
        save(out/'protocol.json',p);save(out/'factor_receipts.json',[r for r in receipts if r['cohort']==cohort])
        save(out/'prior_full_accounts.json',read(p['inputs'][cohort+'_accounts']['path']))
        print('PREPARED',cohort,'native phase calls',len([r for r in receipts if r['cohort']==cohort]),'one-month replicas',len(original_monthly_parity),flush=True)
    save(HERE/'dependency_version_routes.json',route_records)
    save(HERE/'screen_summary.json',dict(native_factor_analysis_calls=len(receipts),results=receipts,new_market_requests=0,new_dividend_requests=0,new_strategy_accounts=0))
    print('COMPLETED120 native diagnostics;all fixed nonoverlap phases;zero data downloads',flush=True)

if __name__=='__main__':main()
