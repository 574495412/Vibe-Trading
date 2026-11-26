"""Record the frozen evaluation decision in each isolated native store."""
from argparse import ArgumentParser
import json
import os
import sqlite3
import sys

from common import HERE,ROOT,read,save


def main():
    parser=ArgumentParser()
    parser.add_argument('--batch',required=True)
    args=parser.parse_args()
    out=HERE/'runtime'/args.batch
    verified=read(out/'verified.json')
    cohort=verified['cohort']
    gate=read(HERE/'results.json')['gates'][cohort]
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'))
    sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path.resolve()==out/'strategy_store.db'
    updated=[]
    for row in verified['accounts'] + verified['failures']:
        status='exploring'
        if row['status']!='ok':
            notes='Native execution stopped at an unresolved corporate action. Return evidence UNKNOWN.'
        elif row['policy']=='downside_blend':
            status='exploring' if gate['passed'] else 'rejected'
            notes=(f"Frozen downside-risk test: risk={gate['risk']}, return={gate['return']}, "
                   f"economic={gate['economic']}, uncertainty={gate['uncertainty']}.")
        else:
            notes='Historical same-pool control for the frozen downside-risk test.'
        result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status=status,
                          invalidation_notes=notes))
        assert result['status']=='ok' and result['hypothesis']['status']==status
        updated.append(result)
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        artifacts=db.execute('select id from artifacts').fetchall()
    db.close()
    retired=[]
    for (artifact,) in artifacts:
        result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=artifact,
                          reason='Historical downside-risk research only'))
        assert result['status']=='ok'
        retired.append(result)
    save(out/'lifecycle_receipts.json',dict(hypotheses=updated,artifacts=retired))
    print('FINALIZED',args.batch,len(updated),'hypotheses',len(retired),'artifacts',flush=True)


if __name__=='__main__':
    main()
