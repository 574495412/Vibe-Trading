"""Record final hypothesis decisions in each isolated native research store."""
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
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path.resolve()==out/'strategy_store.db'
    gates=read(HERE/'gates.json')
    receipts=[]
    for row in read(out/'accounts.json'):
        status='exploring'
        if args.batch.endswith('_accounts_v1'):
            reason='Native bench completed, original batch interrupted by audit clock binding; repeat parity verified.'
        elif row['status']!='ok':
            reason='Native execution stopped at unresolved Dayforce merger. This attempt has no return evidence.'
        elif row['policy']=='baseline_residual':
            gate=gates[row['market']]
            if not gate['joint_passed']:
                status='rejected'
            reason=(f"Historical frozen risk blend gates: predictive={gate['prediction_passed']}, "
                    f"economic={gate['economic_passed']}, paired={gate['paired_primary_passed']}.")
        else:
            reason='Same-contract historical comparison or repaired pure-factor diagnostic.'
        result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],
                            status=status,invalidation_notes=reason))
        assert result['status']=='ok' and result['hypothesis']['status']==status
        artifact=json.loads(SdmStatusTool().execute(action='disable',artifact_id=row['artifact_id'],reason=reason))
        assert artifact['status']=='ok'
        receipts.append(dict(key=row['key'],hypothesis=result,artifact=artifact))
    save(out/'final_lifecycle_receipts.json',receipts)
    print('FINALIZED',args.batch,len(receipts),'hypotheses')


if __name__=='__main__':
    main()
