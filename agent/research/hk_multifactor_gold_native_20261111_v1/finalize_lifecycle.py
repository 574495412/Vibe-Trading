"""Close isolated historical research records without touching Registry or services."""
import os,sys,json,sqlite3
from dataclasses import asdict,replace
from common import HERE,read,save


def main():
    folder=HERE/'runtime'/sys.argv[1];results=read(HERE/'results.json')
    assert not any(results['candidate_gate'].values())
    os.environ.update(VIBE_TRADING_HOME=str(folder),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(folder/'strategy_store.db'),
        VIBE_TRADING_HYPOTHESES_PATH=str(folder/'hypotheses.json'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(folder),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    store=get_store();assert store.db_path.resolve()==(folder/'strategy_store.db').resolve()
    rows=read(folder/'accounts.json');ids=[x['artifact_id'] for x in read(folder/'factor_registration.json')['factors']]+[x['artifact_id'] for x in rows]
    metadata=[]
    for row in rows:
        a=store.get_artifact(row['artifact_id']);before=asdict(a)
        sizing={'stock':'Top3 stock dropout, total target0.8','gold':'Gold ETF2840, target0.8','gold_trend':'Gold ETF2840, target0.8 only above completed10-month average',
            'mix':'StockTop3 total0.4 plus gold0.4','mix_trend':'StockTop3 total0.4 plus conditional gold0.4','benchmark':'ETF2800, target1.0'}[row['policy']]
        corrected=replace(a,position_sizing=sizing+'; one shared HKD100000 cash book, native actual lots/capacity/settlement',
            exit_rules='Scheduled rebalance plus zero-target attempts on every final-month session; no new entries during exit campaign; native terminal guard remains')
        after=store.update_artifact(corrected);assert after is not None
        metadata.append(dict(artifact_id=a.id,before=before,after=asdict(after),financial_inputs_changed=False))
    receipts=[]
    for artifact_id in ids:
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=artifact_id,reason='Historical research only; both stock/gold mixture candidates fail the frozen improvement gate. Controls are references, not deployment approvals.'))
        assert r['status']=='ok';receipts.append(r)
    hyps=[]
    for row in rows:
        candidate=row['policy'] in ['mix','mix_trend']
        r=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='rejected' if candidate else 'exploring',
            invalidation_notes='Candidate rejected: lower CAGR than matched stock control in all cost/claim cases. Other policies and smoke are reference controls only. Previously observed conditional history, no independent OOS or deployment.'))
        assert r['status']=='ok';hyps.append(r)
    with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==len(rows)
    save(folder/'research_artifacts_disabled.json',receipts);save(folder/'sizing_metadata_review.json',metadata);save(folder/'hypothesis_closure.json',hyps)
    print('CLOSED',len(ids),'isolated clones;native benches preserved;descriptive sizing metadata matched to each policy')


if __name__=='__main__':main()
