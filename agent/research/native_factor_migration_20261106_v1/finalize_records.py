"""Close economic decisions through owning native APIs, retaining all benches."""
import argparse
import json
import os
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'agent'))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',required=True);args=parser.parse_args()
    out=HERE/'runtime'/args.batch
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'))
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    rows=json.loads((HERE/f'verification_{args.batch}.json').read_text())['accounts'];receipts=[]
    for row in rows:
        if row['name'] in ['EQ','EQ_M12']:
            status='rejected'
            reason='Frozen candidate fails native net CAGR versus same-contract SPY in the full historical evaluation. Factor IR also below workflow threshold. Historical period already viewed; no independent OOS or trading approval. Preserve positive/negative blocks and all bench results.'
            result=json.loads(SdmStatusTool().execute(action='disable',artifact_id=row['artifact_id'],reason=reason))
            assert result['status']=='ok';receipts.append({'tool':'sdm_status','result':result})
        elif not row['complete']:
            status='exploring';reason='UNKNOWN: native execution failed on unresolved PARA Class B election/successor economics; full-period equal-common comparison unavailable. No bench recorded and no zero-return imputation.'
        else:
            status='exploring';reason='Native historical control completed and independently reconciled. This is a baseline observation, not a newly discovered alpha or approval for paper/live deployment. Independent OOS and capacity unverified.'
        result=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status=status,invalidation_notes=reason))
        assert result['status']=='ok';receipts.append({'tool':'update_hypothesis','result':result})
        artifact=get_store().get_artifact(row['artifact_id'])
        assert artifact.approver is None and len(get_store().get_bench_history(row['artifact_id']))==row['bench_rows']
    (out/'final_lifecycle_receipts.json').write_text(json.dumps(receipts,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({'batch':args.batch,'records':len(rows),'rejected_candidates_disabled':sum(r['name'] in ['EQ','EQ_M12'] for r in rows),'bench_history_preserved':True}))

if __name__=='__main__':main()
