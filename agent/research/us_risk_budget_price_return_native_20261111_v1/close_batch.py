"""Close historical research clones without paper/live activation."""
import json,os,sys,sqlite3
from common import HERE,ROOT,read,save


def main():
    out=HERE/'runtime/accounts_recent_v1';r=read(HERE/'results.json')
    assert r['acceptance']['primary_passed'] and r['acceptance']['doubled_cost_passed']
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'))
    sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
    accounts=read(out/'accounts.json');factors=read(out/'factor_registration.json')['factors'];receipts=[];hypotheses=[]
    for a in factors+accounts:
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=a['artifact_id'],reason='Historical25/25research candidate and controls only;no independent OOS,paper or live activation'))
        assert result['status']=='ok';receipts.append(result)
    for a in accounts:
        result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=a['hypothesis_id'],status='exploring',
            invalidation_notes='Completed native historical account;25/25target met for adaptive standard/stress;history observed and independent validation unproven;research evidence only'))
        assert result['status']=='ok';hypotheses.append(result)
    with sqlite3.connect(out/'strategy_store.db') as db:
        artifacts=db.execute('SELECT id,type,status FROM artifacts ORDER BY id').fetchall();benches=db.execute('SELECT count(*) FROM bench_history').fetchone()[0]
        assert len(artifacts)==11 and all(a[2]=='disabled' for a in artifacts) and benches==8
        save(out/'lifecycle_readback.json',dict(artifacts=artifacts,bench_rows=benches,all_disabled=True))
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    save(out/'disable_receipts.json',receipts);save(out/'hypothesis_closure.json',hypotheses)
    print('CLOSED11isolated research clones;8benches retained;no trading activation')


if __name__=='__main__':main()
