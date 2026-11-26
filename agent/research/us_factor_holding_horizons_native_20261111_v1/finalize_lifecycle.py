"""Close isolated control records, preserving successful native benches."""
import os,sys,json,sqlite3
from common import HERE,read,save

def main():
    folder=HERE/'runtime'/sys.argv[1]
    os.environ.update(VIBE_TRADING_HOME=str(folder),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(folder/'strategy_store.db'),VIBE_TRADING_HYPOTHESES_PATH=str(folder/'hypotheses.json'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(folder),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve()==(folder/'strategy_store.db').resolve()
    rows=read(folder/'accounts.json');ids=[a['artifact_id'] for a in read(folder/'factor_registration.json')['factors']]+[a['artifact_id'] for a in rows]
    receipts=[];hyps=[]
    for id in ids:
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=id,reason='Unchanged historical control and factor horizon diagnosis only; explicit duration units do not confer alpha or deployment qualification.'));assert r['status']=='ok';receipts.append(r)
    for a in rows:
        r=json.loads(UpdateHypothesisTool().execute(hypothesis_id=a['hypothesis_id'],status='exploring',invalidation_notes='Unchanged baseline financial path with additive duration fields; no new strategy discovery or promotion. Long-horizon factor robustness unproven.'));assert r['status']=='ok';hyps.append(r)
    with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==2
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
    save(folder/'research_artifacts_disabled.json',receipts);save(folder/'hypothesis_closure.json',hyps)
    print('CLOSED',len(ids),'isolated clones;2 actual native benches retained')

if __name__=='__main__':main()
