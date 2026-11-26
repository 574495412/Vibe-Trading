"""Frozen configurations, no return-dependent selection."""
from common import read,HERE


def grid():
    p=read(HERE/'protocol.json');cases=[]
    for window,period in p['windows'].items():
        for h in period['horizons']:
            for offset in (0,h//2):
                for policy in p['policies']:
                    for cost in p['costs']:
                        for claim in p['claim_cases']:
                            for halt in p['halt_marks']:
                                cases.append(dict(group='primary',window=window,horizon=h,offset=offset,policy=policy,cost=cost,claim=claim,halt=halt,bonus_value=claim))
        for cost in p['costs']:
            for claim in p['claim_cases']:
                cases.append(dict(group='control',window=window,horizon=63,offset=0,policy='benchmark',cost=cost,claim=claim,halt='last',bonus_value=claim))
    for offset in (0,31):
        for cost in p['costs']:
            for halt in p['halt_marks']:
                cases.append(dict(group='ablation',window='full',horizon=63,offset=offset,policy='lowvol',cost=cost,claim='gross',halt=halt,bonus_value='zero'))
    cases.append(dict(group='strict_guard',window='full',horizon=63,offset=0,policy='lowvol',cost='standard',claim='gross',halt='last',bonus_value='gross'))
    for case in cases:
        case['key']='_'.join(str(case[n]) for n in ['group','window','horizon','offset','policy','cost','claim','halt','bonus_value'])
        case['market']='HK'
    assert len(cases)==469 and len({r['key'] for r in cases})==469
    return cases
