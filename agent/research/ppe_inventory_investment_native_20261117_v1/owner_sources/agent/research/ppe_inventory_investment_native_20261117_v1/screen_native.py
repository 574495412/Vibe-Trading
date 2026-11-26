"""Native factor_analysis, cached-peer dedup and actual isolated SDM lifecycle."""
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from common import HERE, read, save, sha, panel
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def main():
    assert not (HERE/'screen_results.json').exists()
    p=read(HERE/'protocol.json');out=HERE/'runtime'
    for path,digest in read(HERE/'implementation_freeze.json')['files'].items():assert sha(path)==digest,path
    raw=panel(out/'raw.csv');labels=panel(p['inputs']['labels']['path']);matched=panel(out/'matched_baseline.csv')
    count=(raw.notna()&labels.notna()).sum(axis=1);coverage=bool(count.ge(50).all())
    old=read(p['inputs']['peers']['path'])
    names={r['peer']for k in ['compared','skipped']for r in old[k]}
    names.add(str(HERE.parent/'earnings_event_volume_native_20261116_v1/runtime/raw.csv'))
    names.add(str(HERE.parent/'gross_profitability_source_native_20261117_v1/runtime/raw.csv'))
    names.add(str(HERE.parent/'rd_capital_source_native_20261117_v1/runtime/raw.csv'))
    for study,numbers in [('alpha101_conditional_native_20261117_v1',['001','009','046']),('alpha101_interactions_native_20261117_v1',['007','008','017','021','043','101'])]:
        names.update(str(HERE.parent/study/'runtime'/('alpha101_'+n+'.csv'))for n in numbers)
    bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz'
    axes=panel(bundle.parent/'baseline.csv');compared=[];skipped=[];hashes={str(bundle):sha(bundle),str(bundle.parent/'baseline.csv'):sha(bundle.parent/'baseline.csv')}
    with np.load(bundle)as archive:
        for name in sorted(names):
            if name.startswith('cached_Alpha158_model_input:'):
                other=pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
            elif Path(name).is_file():hashes[name]=sha(name);other=panel(name)
            else:skipped.append(dict(peer=name,reason='absent'));continue
            if not other.index.is_unique:skipped.append(dict(peer=name,reason='duplicate_index'));continue
            other=other.reindex_like(raw);support=(raw.notna()&other.notna()).sum(axis=1)
            correlation=raw.corrwith(other,axis=1).where(support>=30).dropna()
            if len(correlation)<20:skipped.append(dict(peer=name,reason='fewer20dates30stocks'));continue
            compared.append(dict(peer=name,dates=len(correlation),mean_abs_pearson=float(correlation.abs().mean())))
    compared.sort(key=lambda r:-r['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,
        scope='Declared sufficient-support cached peers, not entire Registry'))
    save(out/'peer_dependencies.json',hashes)
    store=out/'sdm';store.mkdir()
    os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    meta=Registry().get(p['factor_id']).meta
    registration=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=p['factor_id']+'_'+HERE.name,
        universe='equity_us',source_url=p['source_url'],source_paper='Pinned OpenSourceAP negative InvestPPEInv;strict SECannual point balances/exact12month snapshots',
        formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required'],decay_horizon=21,
        intended_use='Historical predictive research;notacceptedalpha',limitations=';'.join(p['source_differences'])))
    save(out/'sdm_registration.json',registration);assert registration['status']=='ok'
    receipts=[];summaries={}
    if coverage:
        for policy,values in [('raw',raw),('matched_baseline',matched)]:
            summaries[policy]={}
            for name,dates in [('all',raw.index),('first_half',raw.index[:21]),('second_half',raw.index[21:])]:
                target=out/'diagnostics'/policy/name;target.mkdir(parents=True)
                values.loc[dates].to_csv(target/'factor.csv');labels.loc[dates].to_csv(target/'returns.csv')
                result=json.loads(FactorAnalysisTool().execute(factor_csv=str(target/'factor.csv'),return_csv=str(target/'returns.csv'),
                    output_dir=str(target/'analysis'),n_groups=5))
                receipts.append(dict(policy=policy,split=name,result=result));save(out/'factor_receipts.json',receipts)
                assert result['status']=='ok',result
                summaries[policy][name]=read(target/'analysis/ic_summary.json')
    predictive=coverage and len(summaries.get('raw',{}))==3 and all(
        s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55 and s['ic_count']>=(24 if k=='all'else 12)
        for k,s in summaries.get('raw',{}).items())
    admitted=bool(predictive and not duplicate)
    if not admitted:
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],
            reason='Frozen grossPPE+inventory investment coverage/predictive/dedup gate rejected;no sign/fields/weights orperiod rescue'))
        assert result['status']=='ok';save(out/'sdm_disable.json',result)
    save(HERE/'screen_results.json',dict(summaries=summaries,input_coverage_gate=coverage,predictive_gate=bool(predictive),
        duplicate=duplicate,conditional_account_admission=admitted,actual_factor_analysis_calls=len(receipts),
        minimum_joint_stocks=int(count.min()),maximum_joint_stocks=int(count.max()),
        new_accounts=0,new_benches=0,calendar_cagr=None,max_drawdown=None,goal_complete=False))
    print('SCREEN',summaries.get('raw'),';admitted',admitted,flush=True)


if __name__=='__main__':main()
