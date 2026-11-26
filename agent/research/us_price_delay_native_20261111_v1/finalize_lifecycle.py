"""Close isolated annual-delay study records; do not change Registry or services."""
import os,sys,json,sqlite3
from common import HERE,read,save


def main():
    folder=HERE/'runtime'/sys.argv[1];r=read(HERE/'results.json');assert r['candidate_rejected'] and not r['predictive_gate']
    os.environ.update(VIBE_TRADING_HOME=str(folder),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(folder/'strategy_store.db'),VIBE_TRADING_HYPOTHESES_PATH=str(folder/'hypotheses.json'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(folder),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve()==(folder/'strategy_store.db').resolve()
    rows=read(folder/'accounts.json');ids=[a['artifact_id'] for a in read(folder/'factor_registration.json')['factors']]+[a['artifact_id'] for a in rows];receipts=[];hyps=[]
    for id in ids:
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=id,reason='Historical annual daily D1 study;frozen price-delay blend fails predictive and matched economic gates;all controls remain references only.'));assert result['status']=='ok';receipts.append(result)
    for a in rows:
        candidate=a['policy']=='augmented'
        result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=a['hypothesis_id'],status='rejected' if candidate else 'exploring',invalidation_notes='Frozen positive annual dailyD1 and fixed75/25 blend failed cross-window prediction and both return/drawdown controls;no sign orweight rescue.' if candidate else 'Unchanged historical original/common-mask control only;no new alpha or deployment approval.'));assert result['status']=='ok';hyps.append(result)
    with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==6
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
    save(folder/'research_artifacts_disabled.json',receipts);save(folder/'hypothesis_closure.json',hyps)
    print('CLOSED',len(ids),'isolated clones;6 native benches retained')

if __name__=='__main__':main()
