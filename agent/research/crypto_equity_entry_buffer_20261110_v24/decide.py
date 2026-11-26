"""Apply both pre-existing win definitions to every fixed-composition case."""
from common import HERE,read,save
p=read(HERE/'protocol.json');new=read(HERE/'verified_accounts.json');old=p['corrected_parent_accounts'];cases=[]
for c in new:
    if c['policy']!='combined':continue
    matches=[r for r in old if all(r[k]==c[k] for k in ['window','cost','tax'])]
    b=next(r for r in matches if r['policy']=='off');m=next(r for r in matches if r['policy']=='benchmark')
    complete=all(r['complete'] for r in [c,b,m]);tag={k:c[k] for k in ['window','cost','tax']}
    if not complete:
        cases.append({**tag,'status':'UNKNOWN','campaign_status':'UNKNOWN','monthly_status':'UNKNOWN'});continue
    cs,bs=[r['campaign_audit']['stats'] for r in [c,b]]
    evidence=all(s['campaign_evidence_complete']==1 and s['open_campaign_count']==0 and s['campaign_unclassified_trade_count']==0 and s['closed_campaign_count']>0 for s in [cs,bs])
    gates={'positive_profit':c['absolute_profit']>0,'cagr_above_off':c['calendar_cagr']>b['calendar_cagr'],'profit_above_off':c['absolute_profit']>b['absolute_profit'],
        'cagr_above_2800':c['calendar_cagr']>m['calendar_cagr'],'cagr_above_corrected_known_subset':c['calendar_cagr']>max(r['calendar_cagr'] for r in matches if r['complete']),
        'drawdown_at_most35pct':c['max_drawdown']>=-.35,'at_least24months':c['monthly_nav_win']['all_months']>=24}
    campaign=evidence and cs['net_campaign_win_rate']>bs['net_campaign_win_rate']; month=c['monthly_nav_win']['win_rate']>b['monthly_nav_win']['win_rate']
    paired=gates['cagr_above_off'] and gates['profit_above_off'] and campaign
    cases.append({**tag,'status':'COMPLETE','economic_gates':gates,'campaign_status':'PASS' if all(gates.values()) and campaign else 'REJECT' if evidence else 'UNKNOWN',
        'monthly_status':'PASS' if all(gates.values()) and month else 'REJECT','pairwise_return_and_campaign_win':'PASS' if paired else 'REJECT',
        'candidate_cagr':c['calendar_cagr'],'base_cagr':b['calendar_cagr'],'candidate_profit':c['absolute_profit'],'base_profit':b['absolute_profit'],
        'candidate_campaign_win':cs['net_campaign_win_rate'],'base_campaign_win':bs['net_campaign_win_rate'],'candidate_campaign_count':cs['closed_campaign_count'],'base_campaign_count':bs['closed_campaign_count'],
        'candidate_positive_months':c['monthly_nav_win']['winning_months'],'base_positive_months':b['monthly_nav_win']['winning_months'],'months':c['monthly_nav_win']['all_months']})
assert len(cases)==12
summary={'cases':cases,'candidate_cases':12,'paired_improvement_cases':sum(c.get('pairwise_return_and_campaign_win')=='PASS' for c in cases),
    'campaign_pass_cases':sum(c['campaign_status']=='PASS' for c in cases),'monthly_pass_cases':sum(c['monthly_status']=='PASS' for c in cases),
    'campaign_gate':'REJECT_KNOWN_NECESSARY_GATE' if any(c['campaign_status']=='REJECT' for c in cases) else 'UNKNOWN',
    'monthly_gate':'REJECT_KNOWN_NECESSARY_GATE' if any(c['monthly_status']=='REJECT' for c in cases) else 'UNKNOWN',
    'goal_achieved':False,'independent_oos':False,'deployment_qualified':False,'old_failures_preserved':True,'all_artifacts_disabled':True,
    'new_US_backtests':0,'new_factors':0,'new_factor_analysis_calls':0,'prior_native_factor_calls_reused':8,'prior_predictive_stability_failures_retained':8,
    'orders':0,'services_changed':0}
save(HERE/'decisions.json',summary)
print({k:v for k,v in summary.items() if not isinstance(v,list)})
