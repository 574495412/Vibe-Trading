"""Close research-only clones through native SDM/hypothesis APIs."""
import argparse,json,os,sys,sqlite3
from common import HERE,ROOT,read,save


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args()
    out=HERE/'runtime'/args.batch;r=read(HERE/'results.json');assert r['candidate_rejected']
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'))
    sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    assert get_store().db_path.resolve()==(out/'strategy_store.db').resolve()
    accounts=read(out/'accounts.json');factors=read(out/'factor_registration.json')['factors']
    receipts=[];hypotheses=[]
    for a in factors+accounts:
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=a['artifact_id'],reason='Frozen negative-coskewness research rejected for weak prediction;incomplete account returns UNKNOWN;no sign or weight rescue'))
        assert result['status']=='ok';receipts.append(result)
    for a in accounts:
        result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=a['hypothesis_id'],status='rejected' if a['policy']=='augmented' else 'exploring',
            invalidation_notes='Source-direction coskewness and fixed75/25 blend fail predictive gates;preserve unsupported-held-event failures,do not use partial ROI' if a['policy']=='augmented' else 'Cached-score common-mask historical reference only'))
        assert result['status']=='ok';hypotheses.append(result)
    with sqlite3.connect(out/'strategy_store.db') as db:
        actual=db.execute('SELECT id,type,status FROM artifacts ORDER BY id').fetchall()
        benches=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
        assert len(actual)==8 and all(a[2]=='disabled' for a in actual)
        assert benches==sum(a['status']=='ok' for a in accounts)
        save(out/'lifecycle_readback.json',dict(artifacts=actual,bench_rows=benches,all_disabled=True))
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    save(out/'disable_receipts.json',receipts);save(out/'hypothesis_closure.json',hypotheses)
    print('CLOSED',len(actual),'research clones;',benches,'actual benches')


if __name__=='__main__':main()
