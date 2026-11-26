"""Disable only this isolated batch's research clones after failed IC gates."""
import os
import sys
import json
from pathlib import Path
from common import HERE,read,save


def main():
    batch=HERE/'runtime'/sys.argv[1]
    os.environ.update(VIBE_TRADING_HOME=str(batch),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch/'strategy_store.db'),
        VIBE_TRADING_HYPOTHESES_PATH=str(batch/'hypotheses.json'),VIBE_TRADING_ALLOWED_RUN_ROOTS=str(batch),VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path.resolve()==(batch/'strategy_store.db').resolve()
    ids=[r['artifact_id'] for r in read(batch/'factor_registration.json')['factors']]
    ids += [r['artifact_id'] for r in read(batch/'accounts.json') if r.get('artifact_id')]
    outcomes=[]
    for artifact in ids:
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=artifact,
            reason='Historical conditional research only; full3-factor predictive gates failed. No deployment or paper approval.'))
        assert result['status']=='ok',result
        outcomes.append(dict(artifact_id=artifact,result=result))
    save(batch/'research_artifacts_disabled.json',outcomes)
    print('DISABLED',len(ids),'local research clones in',batch.name)


if __name__=='__main__':main()
