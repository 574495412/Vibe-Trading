"""Close only isolated research records, preserving successful and failed runs."""
import os
import sys
import json
import sqlite3
from common import HERE,read,save


def main():
    folder=HERE/'runtime'/sys.argv[1];result=read(HERE/'results.json')
    assert not result['frozen_joint_economic_gate_passed'] and not result['predictive_gate_passed']
    os.environ.update(VIBE_TRADING_HOME=str(folder),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(folder/'strategy_store.db'),
        VIBE_TRADING_HYPOTHESES_PATH=str(folder/'hypotheses.json'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(folder),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve()==(folder/'strategy_store.db').resolve()
    rows=read(folder/'accounts.json')
    ids=[r['artifact_id'] for r in read(folder/'factor_registration.json')['factors']]+[r['artifact_id'] for r in rows]
    receipts=[]
    for artifact_id in ids:
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=artifact_id,
            reason='Historical conditional research only; frozen causal-ridge joint improvement and predictive gates failed. Early TWTR failed account return remains UNKNOWN.'))
        assert r['status']=='ok',r;receipts.append(r)
    hypotheses=[]
    for row in rows:
        r=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='rejected',
            invalidation_notes='Full policy is an unmodified control, not a new discovery. Ridge family fails predictive gates and completed later-period CAGR improvement. Early learned account fails at actual-held TWTR and has UNKNOWN return, not zero or failed-prefix performance.'))
        assert r['status']=='ok',r;hypotheses.append(r)
    with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==sum(r['status']=='ok' for r in rows)
    save(folder/'research_artifacts_disabled.json',receipts);save(folder/'hypothesis_closure.json',hypotheses)
    print('CLOSED',len(ids),'local research clones;actual benches retained;failed-prefix returns excluded')


if __name__=='__main__':main()
