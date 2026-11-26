"""One isolated native-store lifecycle per fresh process;no global store swap."""
import argparse
import json
import os
import sqlite3

from common import HERE,read,save


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True,choices=['accounts_v1','accounts_remaining_v1'])
    batch=HERE/'runtime'/parser.parse_args().batch
    os.environ.update(VIBE_TRADING_HOME=str(batch),VIBE_TRADING_HYPOTHESES_PATH=str(batch/'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch/'strategy_store.db'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(batch),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path.resolve()==(batch/'strategy_store.db').resolve()
    receipts=[]
    for item in read(batch/'factor_registration.json')['factors']:
        response=json.loads(SdmStatusTool().execute(action='disable',artifact_id=item['artifact_id'],reason='Frozen annual RF study,predictive rejection and UNKNOWN direct accounts retained;no promotion'))
        assert response['status']=='ok';receipts.append(response)
    with sqlite3.connect((batch/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        states=db.execute('SELECT id,status,disabled_at FROM artifacts').fetchall()
        assert all(r[1]=='disabled' and r[2] for r in states)
    save(batch/'factor_disable_receipts.json',dict(batch=str(batch),receipts=receipts,all_isolated_artifacts_disabled=True,total_disabled=len(states)))
    print('DISABLED_RESEARCH_CLONES',batch.name,len(states),flush=True)


if __name__=='__main__':main()
