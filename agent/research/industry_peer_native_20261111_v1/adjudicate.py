"""Keep descriptive economics, predictive power and uncertainty as separate gates."""
import json,os,sys
from common import HERE,ROOT,read,save


def main():
    result=read(HERE/'runtime/accounts_v2/verified.json');assert result['all_complete'] and result['actual_benches']==24;protocol=read(HERE/'protocol.json');screen=read(HERE/'screen_summary.json');uncertainty=read(HERE/'uncertainty.json');rows=result['accounts'];gates={}
    thresholds=protocol['prediction']['thresholds']
    for candidate,control in protocol['economic_gate']['candidate_pairs'].items():
        comparisons=[]
        for row in [r for r in rows if r['policy']==candidate]:
            own=next(r for r in rows if r['policy']==control and r['cost']==row['cost'] and r['claim']==row['claim']);spy=next(r for r in rows if r['policy']=='benchmark' and r['cost']==row['cost'] and r['claim']==row['claim']);checks=dict(cagr_above_control=row['calendar_cagr']>own['calendar_cagr'],cagr_above_SPY=row['calendar_cagr']>spy['calendar_cagr'],max_drawdown_limit=row['max_drawdown']>=-protocol['economic_gate']['max_drawdown'],drawdown_no_worse_than_control=row['max_drawdown']>=own['max_drawdown'],replay_return_above_control=row['segments']['replay']['total_return']>own['segments']['replay']['total_return']);comparisons.append(dict(key=row['key'],checks=checks,passed=all(checks.values())))
        diagnostics=[r for r in screen['results'] if r['factor'] in ['raw_industry',candidate]];predictive=[]
        for d in diagnostics:
            r=d['result'];ok=r['ic_count']>=thresholds['min_count'] and r['ic_mean']>thresholds['ic_mean'] and r['ir']>thresholds['ir'] and r['ic_positive_ratio']>thresholds['positive_ratio'];predictive.append(dict(factor=d['factor'],split=d['split'],passed=bool(ok),result=r))
        primary=[r for r in uncertainty['results'] if r['primary'] and r['candidate']==candidate];stat=all(next(i['positive_lower_bound'] for i in r['result']['intervals'] if i['family_size']==8) for r in primary)
        assert len(comparisons)==4 and len(primary)==4 and len(predictive)==6
        economic=all(r['passed'] for r in comparisons);pred=all(r['passed'] for r in predictive);joint=economic and pred and stat
        gross=[r for r in uncertainty['results'] if r['claim']=='gross' and r['candidate']==candidate
               and r['result']['block_length']==protocol['uncertainty']['block_months_main']]
        assert len(gross) in (0,4)
        gross_stat=all(next(i['positive_lower_bound'] for i in r['result']['intervals'] if i['family_size']==8) for r in gross) if gross else None
        gates[candidate]=dict(economic_gate=economic,predictive_gate=pred,local_uncertainty_gate=stat,joint_gate=joint,comparisons=comparisons,predictive_checks=predictive,gross_family_sensitivity_gate=gross_stat,status='rejected_for_promotion' if not joint else 'historical_reference_only',independent_oos=False)
    out=HERE/'runtime/accounts_v2';os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'));sys.path.insert(0,str(ROOT/'agent'))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    receipts=[]
    for row in rows:
        if row['policy'] not in gates:continue
        gate=gates[row['policy']];assert not gate['joint_gate']
        reason=f"Frozen SIC peer momentum experiment: economic={gate['economic_gate']}, predictive={gate['predictive_gate']}, local uncertainty={gate['local_uncertainty_gate']}; joint promotion rejected. Preserve source/cash amendments and all historical outcomes; no parameter rescue."
        r=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row['hypothesis_id'],status='rejected',invalidation_notes=reason));assert r['status']=='ok' and r['hypothesis']['status']=='rejected';receipts.append(r)
        r=json.loads(SdmStatusTool().execute(action='disable',artifact_id=row['artifact_id'],reason=reason));assert r['status']=='ok';receipts.append(r)
    save(HERE/'gates.json',gates);save(out/'evaluation_lifecycle_receipts.json',receipts);print('JOINT_GATES',{k:v['joint_gate'] for k,v in gates.items()},flush=True)

if __name__=='__main__':main()
