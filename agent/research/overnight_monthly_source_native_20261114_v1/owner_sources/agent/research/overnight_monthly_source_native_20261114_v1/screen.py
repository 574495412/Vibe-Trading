"""Native monthly input/Registry/factor_analysis;no independent return engine."""
from datetime import datetime,timezone
from pathlib import Path
import importlib.util
import json
import os
import shutil

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from common import HERE,ROOT,read,sha,save
from backtest.loaders.monthly_overnight_inputs import monthly_overnight_inputs
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool


def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    protocol=read(HERE/'protocol.json');out=HERE/'runtime/analysis';out.mkdir(exist_ok=False)
    for p,h in protocol['input_hashes'].items():assert sha(p)==h,p
    sources=read(HERE/'source_receipts.json')
    for row in sources:assert row['status']==200 and sha(row['path'])==row['sha256']
    owners=[ROOT/p for p in ['agent/backtest/loaders/monthly_overnight_inputs.py',
        'agent/backtest/loaders/monthly_overnight_inputs.md','agent/src/factors/zoo/core/equity_overnight_month.py',
        'agent/tests/test_monthly_overnight_inputs.py','agent/tests/factors/test_core_registry.py',
        'agent/src/factors/registry.py','agent/src/factors/factor_analysis_core.py','agent/src/tools/factor_analysis_tool.py',
        'agent/backtest/loaders/cboe_vix.py','agent/src/skills/factor-research/SKILL.md',
        'agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners+=list(HERE.glob('*.py'))+[HERE/'protocol.json',HERE/'tests.log']
    hashes={str(p):sha(p)for p in owners}
    deps=dict(protocol['input_hashes']);deps.update({r['path']:r['sha256']for r in sources})
    for p in owners:
        dest=HERE/'owner_sources'/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=hashes,
        input_hashes=deps,source_sign=1,new_financial_outcomes_observed=False))
    p=protocol['inputs'];price=panel(p['price']);blocked=panel(p['nonordinary'])
    baseline=panel(p['baseline']);labels=panel(p['labels']);dates,codes=baseline.index,baseline.columns
    assert len(dates)==42 and len(codes)==495 and dates.equals(labels.index)and codes.equals(labels.columns)
    assert price.columns.equals(codes)and price.index.equals(blocked.index)and codes.equals(blocked.columns)
    columns=['historical_symbol','date']+['nominal_candidate_'+k for k in ['open','high','low','close']]
    source=ds.dataset(p['nominal']).to_table(columns=columns,
        filter=ds.field('historical_symbol').isin([s.removesuffix('.US')for s in codes])).to_pandas()
    source['date']=pd.to_datetime(source['date']);assert not source.duplicated(['historical_symbol','date']).any()
    parse_counts={}
    for name in columns[2:]:
        before=source[name];after=pd.to_numeric(before,errors='coerce')
        parse_counts[name]=dict(source_nonmissing=int(before.notna().sum()),non_numeric_to_unknown=int((before.notna()&after.isna()).sum()))
        source[name]=after
    save(out/'nominal_numeric_parse.json',parse_counts)
    nominal={k:source.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+k)
        .rename(columns=lambda s:s+'.US').reindex(index=price.index,columns=codes).rename_axis(columns=None)
        for k in ['open','high','low','close']}
    inputs=monthly_overnight_inputs(price,nominal,blocked,dates,baseline.notna(),cash_dividends_included=False)
    for name,frame in inputs['panel'].items():frame.to_csv(out/(name+'.csv'))
    for name,frame in inputs.items():
        if name!='panel':frame.to_csv(out/(name+'.csv'))
    for name,frame in nominal.items():frame.to_csv(out/('nominal_'+name+'.csv'))
    registry=Registry();factor=protocol['factor_id'];raw=registry.compute(factor,inputs['panel'])
    raw.to_csv(out/'raw.csv');labels.to_csv(out/'labels.csv');save(HERE/'registry_metadata.json',registry.get(factor).meta)
    assert sha(out/'raw.csv')==read(HERE/'technical_preflight/sparse_future_correction.json')['primary_raw_sha256']
    prefix=[]
    for cutoff in [dates[0],dates[20],dates[-1]]:
        changed=price.copy();changed.loc[changed.index>cutoff]*=7
        changed_nominal={k:v.copy()for k,v in nominal.items()}
        for v in changed_nominal.values():v.loc[v.index>cutoff]*=3
        changed_blocked=blocked.copy();changed_blocked.loc[changed_blocked.index>cutoff]=True
        future=monthly_overnight_inputs(changed,changed_nominal,changed_blocked,dates,baseline.notna(),cash_dividends_included=False)
        keep=dates[dates<=cutoff]
        shorter=monthly_overnight_inputs(price.loc[:cutoff],{k:v.loc[:cutoff]for k,v in nominal.items()},
            blocked.loc[:cutoff],keep,baseline.loc[keep].notna(),cash_dividends_included=False)
        for name,frame in inputs['panel'].items():
            pd.testing.assert_frame_equal(frame.loc[:cutoff],future['panel'][name].loc[:cutoff],check_exact=True)
            pd.testing.assert_frame_equal(frame.loc[:cutoff],shorter['panel'][name],check_exact=True)
        pd.testing.assert_frame_equal(raw.loc[:cutoff],registry.compute(factor,{k:v.loc[:cutoff]for k,v in future['panel'].items()}),check_exact=True)
        pd.testing.assert_frame_equal(raw.loc[:cutoff],registry.compute(factor,shorter['panel']),check_exact=True)
        prefix.append(dict(cutoff=str(cutoff.date()),native_input_rebuilds=2,exact=True))
    catalog=read(p['peer_catalog']);peers=sorted({r['peer']for k in ['compared','skipped']for r in catalog[k]})
    virtual=[name for name in peers if name.startswith('cached_Alpha158_model_input:')]
    real=[name for name in peers if not name.startswith('cached_Alpha158_model_input:')]
    bundle=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz'
    axes_file=bundle.parent/'baseline.csv'
    for path in real+[str(bundle),str(axes_file)]:deps[path]=sha(path)
    compared=[];skipped=[]
    def peer_frames():
        for path in real:yield path,panel(path)
        axes=panel(axes_file)
        with np.load(bundle)as archive:
            for name in virtual:yield name,pd.DataFrame(archive[name.split(':',1)[1]],index=axes.index,columns=axes.columns)
        yield 'Registry_intraday_12minus1',registry.compute('core_equity_intraday_momentum_252_21',
            dict(open=nominal['open'],close=nominal['close'])).reindex(dates)
        monthly=inputs['monthly_close'].pct_change(fill_method=None).reindex(dates.to_period('M'));monthly.index=dates
        yield 'same_calendar_month_price_return',monthly
    for name,frame in peer_frames():
        if not frame.index.is_unique:skipped.append(dict(peer=name,reason='duplicate_index'));continue
        frame=frame.reindex(index=dates,columns=codes).apply(pd.to_numeric,errors='coerce')
        shared=(raw.notna()&frame.notna()).sum(axis=1)
        corr=raw.corrwith(frame,axis=1,method='pearson').where(shared>=30).dropna()
        if len(corr)<20:skipped.append(dict(peer=name,reason='fewer_than20dates_with30stocks'));continue
        compared.append(dict(peer=name,matched_dates=len(corr),mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda r:-r['mean_abs_pearson']);duplicate=any(r['mean_abs_pearson']>.99 for r in compared)
    save(out/'deduplication.json',dict(compared=compared,skipped=skipped,duplicate=duplicate,
        scope='Supported cached inputs/peers plus explicitday12-1/monthlytotal;not every Registryfactor'))
    save(out/'additional_input_hashes.json',deps)
    store=out/'sdm';store.mkdir()
    os.environ.update(VIBE_TRADING_HOME=str(store),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store/'strategy_store.db'),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve()==(store/'strategy_store.db').resolve()
    meta=registry.get(factor).meta
    registration=json.loads(SdmRegisterTool().execute(artifact_type='factor',name=factor+'_'+HERE.name,
        universe='equity_us',source_url=protocol['source'],source_paper='LouPolkSkouras2019Section3Table1PanelA',
        formula_latex=meta['formula_latex'],theme=meta['theme'],columns_required=meta['columns_required']+meta['extras_required'],
        intended_use='Monthlyprice-only predictive characteristic;not pureovernight profits',
        limitations=';'.join(protocol['source_differences']),developer='LocalVibeResearch',model_version=HERE.name))
    save(out/'sdm_registration.json',registration);assert registration['status']=='ok'
    coverage=bool(raw.notna().sum(axis=1).ge(50).all());receipts=[];summaries={}
    if coverage:
        for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
            folder=out/'diagnostics'/split;folder.mkdir(parents=True)
            raw.loc[subset].to_csv(folder/'factor.csv');labels.loc[subset].to_csv(folder/'returns.csv')
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(folder/'factor.csv'),return_csv=str(folder/'returns.csv'),
                output_dir=str(folder/'analysis'),n_groups=5))
            receipts.append(dict(split=split,result=result));save(out/'factor_receipts.json',receipts)
            assert result['status']=='ok',result
            summaries[split]=read(folder/'analysis/ic_summary.json')
    gate=coverage and all(s['ic_mean']>.03 and s['ir']>.5 and s['ic_positive_ratio']>.55
        and s['ic_count']>=(24 if name=='all'else 12)for name,s in summaries.items())
    if not(gate and not duplicate):
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=registration['artifact']['id'],
            reason='Frozen positive overnight characteristic fails predictive/input/dedup gates;no sign or window rescue'))
        save(out/'sdm_disable.json',result);assert result['status']=='ok'
    save(HERE/'screen_results.json',dict(summaries=summaries,input_coverage_gate=coverage,predictive_gate=bool(gate),
        duplicate=duplicate,conditional_account_admission=bool(gate and not duplicate),actual_factor_analysis_calls=len(receipts),
        raw_finite_cells=int(raw.notna().sum().sum()),known_by_decision={str(day.date()):int(raw.loc[day].notna().sum())for day in dates},
        prefix_checks=prefix,source_price_contract='All cash dividends excluded;provider opens not TAQfirsthalfhourVWAP',
        accounts=0,benches=0,goal_complete=False))
    for path,h in {**hashes,**deps}.items():assert sha(path)==h,path
    save(out/'completion.json',dict(status='complete',FA=len(receipts),accounts=0,benches=0,owner_and_source_hashes_unchanged=True))
    print('OVERNIGHT_NATIVE_SCREEN',summaries,'coverage',coverage,'duplicate',duplicate,flush=True)


if __name__=='__main__':main()
