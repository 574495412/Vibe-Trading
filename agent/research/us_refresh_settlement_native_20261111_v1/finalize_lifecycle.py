"""Disable only isolated execution-study clones and preserve their benches."""
import os,sys,json,sqlite3
from common import HERE,read,save


def main():
    folder=HERE/'runtime'/sys.argv[1];result=read(HERE/'results.json');assert not any(result['candidate_execution_gate'].values())
    os.environ.update(VIBE_TRADING_HOME=str(folder),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(folder/'strategy_store.db'),VIBE_TRADING_HYPOTHESES_PATH=str(folder/'hypotheses.json'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(folder),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve()==(folder/'strategy_store.db').resolve()
    rows=read(folder/'accounts.json');ids=[r['artifact_id'] for r in read(folder/'factor_registration.json')['factors']]+[a['artifact_id'] for a in rows];receipts=[];hyps=[]
    for id in ids:
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=id,reason='Historical execution-policy factorial only;all3 frozen candidates fail cross-window return/drawdown improvement;controls are references,not deployment qualification.'));assert r['status']=='ok';receipts.append(r)
    for a in rows:
        candidate=a['policy']!='drop1_retry0'
        r=json.loads(UpdateHypothesisTool().execute(hypothesis_id=a['hypothesis_id'],status='rejected' if candidate else 'exploring',invalidation_notes='Frozen candidate failed joint economic gate across both costs/windows;no retry-day/dropout rescue. Original control and old factor failures retained.' if candidate else 'Exact unmodified original financial path;historical reference only,no new alpha.'));assert r['status']=='ok';hyps.append(r)
    with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==8
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
    save(folder/'research_artifacts_disabled.json',receipts);save(folder/'hypothesis_closure.json',hyps)
    print('CLOSED',len(ids),'isolated clones;8 actual native benches retained')

if __name__=='__main__':main()
