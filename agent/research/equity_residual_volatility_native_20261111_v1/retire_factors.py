"""Retire the research-only factor registrations through the native API."""
from argparse import ArgumentParser
import json
import os
import sys

from common import HERE, ROOT, read, save


def main():
    parser=ArgumentParser()
    parser.add_argument('--batch',required=True)
    args=parser.parse_args()
    out=HERE/'runtime'/args.batch
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'))
    sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path.resolve()==out/'strategy_store.db'
    receipts=[]
    for item in read(out/'factor_registration.json')['factors']:
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=item['artifact_id'],
                          reason='Historical factor diagnostics; frozen research lifecycle'))
        assert result['status']=='ok',result
        receipts.append(result)
    save(out/'factor_retirement_receipts.json',receipts)
    print('RETIRED',args.batch,len(receipts),'factor records')


if __name__=='__main__':
    main()
