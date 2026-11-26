"""Disable isolated research clones without changing Registry or services."""
import os,sys,json,sqlite3
from common import HERE,read,save

def main():
    folder=HERE/'runtime'/sys.argv[1];result=read(HERE/'results.json')
    assert not result['predictive_gate_passed']
    os.environ.update(VIBE_TRADING_HOME=str(folder),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(folder/'strategy_store.db'),VIBE_TRADING_HYPOTHESES_PATH=str(folder/'hypotheses.json'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(folder),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve()==(folder/'strategy_store.db').resolve()
    rows=read(folder/'accounts.json');ids=[r['artifact_id'] for r in read(folder/'factor_registration.json')['factors']]+[r['artifact_id'] for r in rows]
    receipts=[];hypotheses=[]
    for artifact_id in ids:
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=artifact_id,reason='Historical compact Alpha158 feature expansion fails frozen predictive gate; actual-held failed accounts retain UNKNOWN returns; no deployment qualification.'));assert r['status']=='ok';receipts.append(r)
    for row in rows:
        candidate=row['policy']=='learned'
        r=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='rejected' if candidate else 'exploring',invalidation_notes='New12-feature family fails cross-window prediction; candidate accounts incomplete at actual held events. No complete return or sign/parameter rescue. Full policy is an unchanged historical control.' if candidate else 'Unchanged historical reference control only, not a new alpha or deployment approval.'));assert r['status']=='ok';hypotheses.append(r)
    with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==sum(r['status']=='ok' for r in rows)
    save(folder/'research_artifacts_disabled.json',receipts);save(folder/'hypothesis_closure.json',hypotheses)
    print('CLOSED',len(ids),'isolated research clones;native benches preserved')

if __name__=='__main__':main()
