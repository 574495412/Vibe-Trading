"""Freeze source/model/data/conditional account contract before stock fits."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,platform,shutil,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def main():
    assert not (HERE/'protocol.json').exists() and not (HERE/'runtime').exists()
    from src.quantlib.source_gru import FEATURES,PARAMETERS
    assert read(HERE/'source_conformance.json')['status']=='source_training_conformance_passed'
    assert '12 passed' in (HERE/'tests_model.log').read_text()
    inputs=read(HERE.parent/'qlib_daily_lgbm_native_20261115_v1/daily_inputs_prepared.json')['outputs']
    meta_path=HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/metadata.json';inputs[str(meta_path)]=sha(meta_path)
    original=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
    for paths in [inputs,original]:
        for name,digest in paths.items():assert sha(name)==digest,name
    sources={str(p):sha(p) for p in (HERE/'references').iterdir() if p.is_file()}
    sys.path.append('/Users/chrise/.cache/lol-agent/feature-venv311/lib/python3.11/site-packages')
    import torch,numpy,pandas
    assert torch.__version__=='2.6.0'
    dependency_paths=[Path(torch.__file__),Path(torch._C.__file__),Path(torch.__file__).parent/'lib/libtorch_cpu.dylib']
    dependency_paths=[p for p in dependency_paths if p.exists()]
    assert len(dependency_paths)==3
    deps={str(p):sha(p) for p in dependency_paths}
    protocol=dict(frozen_at=datetime.now(timezone.utc).isoformat(),head='915f2713e2d5476a26663c69f32c5a9a1d4bea64',
        before_first_real_stock_fit=True,source_commit='54355232463878d2eebb91fe0ee5fa7fa1f5976c',
        hypothesis='Pinned Qlib GRU learns temporal interactions of20selected Alpha158 fields over20actual past sessions;distinct sequence architecture,old staticML and individual factor failures retained',
        statistical_model=PARAMETERS,feature_names=list(FEATURES),
        labels='Exact cached source close[t+2]/close[t+1]-1,CSRankNorm(averagepercentilerank-.5)*3.46 on finite eligible cross-section;rawlabel UNKNOWN retained;not two-session holding',
        learning_clock='Existing native matured_session_split24priorcalendar months,last6valid,min12train,currentrefitmonth excluded;whole-day partitions,knownendpoints,trainend<=firstvalidday;42monthlyrefits,877dailyforecasts',
        temporal_contract='20actual XNYS slots perstock,oldestfirst,current/past only;no leftpad/crossstock/futurefill;all rawcontextslots retained independent of missingfuturelabels;native datemajor sampleorder',
        normalizer='Training-only eligible point rows irrespective of target availability;float64 median/(MAD+1e-12)*1.4826,clip+/-3,model-only NaN0;raw NaN neverfilled',
        predictive_gate=dict(ic_gt=.03,ir_gt=.5,positive_ratio_gt=.55,full_and_halves_required=True,min_daily_stocks=50,absolute_duplicate_Pearson_gt=.99),
        conditional_account='Only after native FA/full-halves predictive and duplicate admission: six native accounts=sourceGRU/raw,dailybaseline75%+GRU25% cross-sectional standardscoreblend,same-mask dailybaselinecontrol,each standard/stress. DailyTop10/drop1,originalmonthlyadaptivebudget carriedcausally;USD10000/fixedUS495/original503executionpool/2023Apr3-2026Sep30/cashwhole/originalsettlement/no leverage/no cashdividends;original .003notionalmin1/.001slippage,stressx2. Originalmonthly34.40/19.98 reference separate. Hypothesis/config/SignalEngine/backtest/link/actualSQLitebench mandatory',
        no_rescue='No architecture/sign/fields/steps/labels/seed/backend/batch/epochs/patience/window/gate/fees/holding changes after stock fits. Resource failure UNKNOWN;no baseline fallback,window truncation or selected partial result',
        known_differences=['Local rollingUS495/current-vintage/nativeAlpha158/float32bank,not originalCSI3002008-2020SDKdataset',
            'Keepfullpastcontext independent of targetUNKNOWN instead of sourceDK_L DropnaLabel missingrowffill+bfill;native date-major sampleorder',
            'CPU2threads/workers0/seed0/deterministicTorch2.6.0,not sourceGPU0/workers20/seedNone',
            'Sourceprice/securitycontinuity/eventhistorical-firstseen incomplete;no independentOOS on repeatedly inspected window',
            'SourceChinaCNY100m/Top50/drop5/closefills/lowfees cannot stand in for originalcashUSgoalaccount'],
        sources=sources,inputs=inputs,original14financial_files_exact=original,dependency_files=deps,
        environment=dict(python=sys.version,numpy=numpy.__version__,pandas=pandas.__version__,torch=torch.__version__,machine=platform.machine(),cpu_count=os.cpu_count()),
        resources=dict(minimum_free_bytes=300*1024**2,maximum_study_bytes=256*1024**2,threads=2,model_workers=0,retain_all_checkpoints=True,no_model_timeout_or_early_truncated_publication=True),
        new_market_SEC_news_action_dividend_requests=0,goal_complete=False,independent_OOS=False)
    assert shutil.disk_usage(HERE).free>protocol['resources']['minimum_free_bytes']
    save(HERE/'protocol.json',protocol)
    owners=['agent/src/quantlib/session_sequence_learning.py','agent/src/quantlib/session_sequence_learning.md',
            'agent/src/quantlib/source_gru.py','agent/src/quantlib/source_gru.md','agent/src/quantlib/session_factor_learning.py',
            'agent/src/quantlib/annual_forest.py','agent/src/tools/factor_analysis_tool.py','agent/src/factors/factor_analysis_core.py',
            'agent/tests/test_session_sequence_learning.py','agent/tests/test_source_gru.py','agent/tests/test_session_factor_learning.py',
            'agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']
    paths=[ROOT/p for p in owners]+[p for p in HERE.iterdir() if p.is_file() and p.name!='freeze.log']
    snapshot=HERE/'owner_sources'
    for name in owners:
        q=snapshot/name;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,q)
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_first_real_stock_fit=True,
         files={str(p):sha(p) for p in paths},source_files=sources,input_files=inputs,dependency_files=deps))
    print('FROZEN_SEQUENCE_STUDY',len(inputs),len(sources),len(paths),'original14exact',len(original))

if __name__=='__main__':main()
