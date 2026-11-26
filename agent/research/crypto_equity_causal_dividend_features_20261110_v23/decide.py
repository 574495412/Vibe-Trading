"""Evaluate frozen joint economic/win gates without selecting a favorable window."""
from common import HERE,read,save

rows=[r for r in read(HERE/'verified_accounts.json') if r['claim']=='gross']
by={(r['window'],r['cost'],r['tax'],r['policy']):r for r in rows}
groups=[]
for method in ['adx25','buffer']:
    cases=[]
    for window in ['full','replay']:
        for cost in ['standard','stress']:
            for tax in [0.,.1,.2]:
                c,b,m=[by[window,cost,tax,policy] for policy in [method,'off','benchmark']]
                complete=all(r['complete'] for r in [c,b,m])
                item={'window':window,'cost':cost,'tax':tax,'method':method}
                if not complete: item.update(status='UNKNOWN',campaign_status='UNKNOWN',monthly_status='UNKNOWN')
                else:
                    stats=[r['campaign_audit']['stats'] for r in [c,b]]
                    evidence=all(s['campaign_evidence_complete']==1 and s['open_campaign_count']==0 and s['campaign_unclassified_trade_count']==0 and s['closed_campaign_count']>0 for s in stats)
                    other=[x for x in rows if x['complete'] and x['window']==window and x['cost']==cost and x['tax']==tax and x['policy']!=method]
                    gates={'positive_profit':c['absolute_profit']>0,'cagr_above_off':c['calendar_cagr']>b['calendar_cagr'],
                        'profit_above_off':c['absolute_profit']>b['absolute_profit'],'cagr_above_2800':c['calendar_cagr']>m['calendar_cagr'],
                        'cagr_above_all_rerun_known_hypotheses':c['calendar_cagr']>max(x['calendar_cagr'] for x in other),
                        'drawdown_at_most35pct':c['max_drawdown']>=-.35,'at_least24months':c['monthly_nav_win']['all_months']>=24}
                    win=evidence and stats[0]['net_campaign_win_rate']>stats[1]['net_campaign_win_rate']
                    month=c['monthly_nav_win']['win_rate']>b['monthly_nav_win']['win_rate']
                    paired=gates['cagr_above_off'] and gates['profit_above_off'] and win
                    item.update(status='COMPLETE',economic_gates=gates,campaign_evidence_complete=evidence,
                        campaign_status='PASS' if all(gates.values()) and win else 'REJECT' if evidence else 'UNKNOWN',
                        monthly_status='PASS' if all(gates.values()) and month else 'REJECT',pairwise_return_and_campaign_win='PASS' if paired else 'REJECT',
                        candidate_cagr=c['calendar_cagr'],base_cagr=b['calendar_cagr'],candidate_profit=c['absolute_profit'],base_profit=b['absolute_profit'],
                        candidate_campaign_win=stats[0]['net_campaign_win_rate'],base_campaign_win=stats[1]['net_campaign_win_rate'],
                        candidate_campaign_count=stats[0]['closed_campaign_count'],base_campaign_count=stats[1]['closed_campaign_count'],
                        candidate_positive_months=c['monthly_nav_win']['winning_months'],base_positive_months=b['monthly_nav_win']['winning_months'],months=c['monthly_nav_win']['all_months'])
                cases.append(item)
    groups.append({'method':method,'case_count':len(cases),'paired_improvement_cases':sum(c.get('pairwise_return_and_campaign_win')=='PASS' for c in cases),
        'campaign_pass_cases':sum(c['campaign_status']=='PASS' for c in cases),'monthly_pass_cases':sum(c['monthly_status']=='PASS' for c in cases),
        'campaign_gate':'REJECT_KNOWN_NECESSARY_GATE' if any(c['campaign_status']=='REJECT' for c in cases) else 'UNKNOWN',
        'monthly_gate':'REJECT_KNOWN_NECESSARY_GATE' if any(c['monthly_status']=='REJECT' for c in cases) else 'UNKNOWN',
        'cases':cases,'independent_oos':False,'deployment_qualified':False})
save(HERE/'decisions.json',{'methods':groups,'goal_achieved':False,'source_contract_engineering_pass':True,'factor_stability_gates_passed':0,
    'historical_joint_improvement_proven_across_both_markets':False,'all_artifacts_disabled':True,'US_new_backtests':0,'orders':0,'services_changed':0,
    'old_failures_preserved':True,'all_legacy_frontier_superiority':'NOT_PROVEN: old different-contract metrics not comparable; only a fixed subset rerun'})
print([(g['method'],g['paired_improvement_cases'],g['campaign_pass_cases'],g['monthly_pass_cases'],g['campaign_gate']) for g in groups])
