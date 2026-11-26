"""Retire isolated historical hypotheses and artifacts after bench verification."""
from argparse import ArgumentParser
import json
import os
import sqlite3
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
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path.resolve()==out/'strategy_store.db'
    verified=read(out/'verified.json')
    valid={r['hypothesis_id']:r for r in verified['accounts']}
    gates=read(HERE/'results.json')['gates']
    changes=[]
    for h in read(out/'hypotheses.json'):
        row=valid.get(h['hypothesis_id'])
        status='exploring'
        if row is None:
            reason='Interrupted before native completion because of ENOSPC. No return evidence for this attempt.'
        elif row['policy']=='inverse_risk' and not gates[row['market']]['passed']:
            status='rejected'
            reason='Frozen risk weighting experiment did not pass the joint economic and paired uncertainty gate.'
        else:
            reason='Verified native historical control, merger accounting reconciliation or CVR sensitivity.'
        result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=h['hypothesis_id'],
                            status=status,invalidation_notes=reason))
        assert result['status']=='ok' and result['hypothesis']['status']==status
        changes.append(result)
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        artifacts=db.execute('select id, status from artifacts').fetchall()
    db.close()
    retired=[]
    for artifact,status in artifacts:
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=artifact,
                          reason='Historical allocation or accounting evidence only'))
        assert r['status']=='ok'
        retired.append(r)
    save(out/'final_lifecycle_receipts.json',dict(hypotheses=changes,artifacts=retired))
    print('RETIRED',args.batch,len(changes),'hypotheses',len(retired),'artifacts')


if __name__=='__main__':
    main()
