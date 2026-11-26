"""Close only isolated research clones; retain all native benches."""
import os,sys,json,sqlite3
from dataclasses import asdict,replace
from common import HERE,read,save

def main():
    folder=HERE/'runtime'/sys.argv[1];results=read(HERE/'results.json')
    os.environ.update(VIBE_TRADING_HOME=str(folder),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(folder/'strategy_store.db'),VIBE_TRADING_HYPOTHESES_PATH=str(folder/'hypotheses.json'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(folder),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    store=get_store();assert store.db_path.resolve()==(folder/'strategy_store.db').resolve()
    rows=read(folder/'accounts.json');ids=[x['artifact_id'] for x in read(folder/'factor_registration.json')['factors']]+[x['artifact_id'] for x in rows]
    metadata=[];hyps=[];receipts=[]
    for row in rows:
        a=store.get_artifact(row['artifact_id']);before=asdict(a)
        policy=row['policy'].removesuffix('_feasible')
        sizing={'stock':'Top3 stock dropout, total target0.8','mix':'StockTop3 total0.4 plus gold0.4','mix_trend':'StockTop3 total0.4 plus conditional gold0.4'}[policy]
        corrected=replace(a,position_sizing=sizing+('; stock-only native entry filter' if row['policy'].endswith('_feasible') else '; unchanged unfiltered control')+'; one HKD100000 native cash book',exit_rules='Scheduled rebalance and zero-target attempts each final-month actual session; native cash/dated lots/partial capacity')
        after=store.update_artifact(corrected);assert after is not None
        metadata.append(dict(artifact_id=a.id,before=before,after=asdict(after),financial_inputs_changed=False))
        candidate=row['policy'].endswith('_feasible');passed=results['candidate_gate'].get(row['policy'],False)
        note='Historical parent-improvement gate '+('passed' if passed else 'failed')+'; previously observed fixed cohort, no independent OOS or deployment. All clones disabled.' if candidate else 'Matched historical control only; no deployment approval.'
        r=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='rejected' if candidate and not passed else 'exploring',invalidation_notes=note));assert r['status']=='ok';hyps.append(r)
    for artifact_id in ids:
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=artifact_id,reason='Isolated historical execution-policy research only; native benches retained; no deployment qualification.'));assert r['status']=='ok';receipts.append(r)
    with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==len(rows)
    save(folder/'research_artifacts_disabled.json',receipts);save(folder/'sizing_metadata_review.json',metadata);save(folder/'hypothesis_closure.json',hyps)
    print('CLOSED',len(ids),'isolated clones; actual native benches retained')

if __name__=='__main__':main()
