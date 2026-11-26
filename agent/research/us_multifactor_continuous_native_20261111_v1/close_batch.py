"""Disable isolated research clones via the owning native lifecycle API."""
import argparse
import json
import os
import sqlite3
import sys
from common import HERE,ROOT,read,save


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args()
    out=HERE/'runtime'/args.batch
    assert read(out/'completion.json')['attempts']==4
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),
                      VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'))
    sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    store=get_store();assert store.db_path.resolve()==(out/'strategy_store.db').resolve()
    receipts=[]
    for f in read(out/'factor_registration.json')['factors']:
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=f['artifact_id'],reason='Unchanged factor clones used for continuous-account historical research only'))
        assert result['status']=='ok'
        receipts.append(result)
    save(out/'factor_disable_receipts.json',receipts)
    with sqlite3.connect(out/'strategy_store.db') as db:
        artifacts=db.execute('SELECT id,type,status FROM artifacts ORDER BY id').fetchall()
        benches=db.execute('SELECT count(*) FROM bench_history').fetchone()[0]
        assert len(artifacts)==7 and all(r[2]=='disabled' for r in artifacts)
        assert benches==4
        save(out/'lifecycle_readback.json',dict(artifacts=artifacts,bench_rows=benches,all_disabled=True))
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)')


if __name__=='__main__':main()
