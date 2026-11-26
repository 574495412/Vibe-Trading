"""Close the goal-rejected cases through the native hypothesis lifecycle."""
import json,os
from common import HERE,read,save


def main():
    r=read(HERE/'native_results.json')
    assert r['completed_accounts']==r['actual_initial_benches']==6
    assert not any(row['meets_50_25'] for row in r['accounts'])
    out=HERE/'runtime/accounts'
    os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    receipts=[]
    for row in r['accounts']:
        note=('Retained control;current50%calendarCAGR/25%DD goal not reached. '
              if row['policy']!='variance_gap' else
              'Frozen dailySPY/VIX variance-gap local budget does not reach current50/25 goal. '
              'Any positive historical difference is retained,not an independent-alpha or paperVRP claim. ')
        note+=f"Actual native run={row['run_dir']};CAGR={row['calendar_cagr']};DD={row['max_drawdown']}. "
        note+='Keep originalbaseline,all controls,4lowbudget months,source/currentvintage limits;no postresult parameter rescue or deployment.'
        response=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],
            status='rejected',invalidation_notes=note))
        assert response['status']=='ok';receipts.append(response)
    save(HERE/'hypothesis_closure_receipts.json',receipts)
    print('VARIANCE_GAP_HYPOTHESES_CLOSED',len(receipts),flush=True)


if __name__=='__main__':main()
