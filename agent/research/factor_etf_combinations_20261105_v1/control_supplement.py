"""Add comparable single-factor controls, without changing candidate evidence."""
from datetime import datetime, timezone
from decimal import localcontext
from pathlib import Path
from .run import HERE,read,save,sha,clocks,metrics
from .account import simulate
from .verify import verify_account


def main():
    out=HERE/'execution';registration=read(HERE/'control_supplement_registration.json')
    assert sha(out/'summary.json')==registration['existing_summary_sha256']
    data=read(HERE/'data.json');formation=read(out/'formation.json')
    for row in formation.values():row['weights'].update(registration['controls'])
    save(out/'control_formation.json',formation)
    save(out/'control_implementation_seal.json',{'at_utc':datetime.now(timezone.utc).isoformat(),
        'sources':{str(p):sha(p) for p in [Path(__file__),HERE/'account.py',HERE/'run.py',HERE/'verify.py',HERE/'control_supplement_registration.json',out/'control_formation.json']},
        'candidate_changes':False,'orders_enabled':False})
    dates,settles,pays=clocks(data);clock=read(out/'clocks.json');results=[];audits=[]
    for cost,settings in read(HERE/'protocol.json')['costs'].items():
        for name in registration['controls']:
            label=cost+'__'+name;folder=out/label;folder.mkdir(exist_ok=False)
            result=simulate(name,settings,data,formation,dates,settles,pays)
            summary={'name':name,'cost':cost,**metrics(result),'orders_enabled':False,'independent_oos_verified':False}
            save(folder/'account.json',result);save(folder/'summary.json',summary)
            with localcontext() as context:
                context.prec=40
                audit=verify_account(label,data,formation,clock)
            save(folder/'verification.json',audit);results.append(summary);audits.append(audit)
            print({k:summary[k] for k in ['name','cost','return','cagr','max_close_drawdown','average_gross']},flush=True)
    save(out/'control_summary.json',{'accounts':results,'audits':audits,'completed_at_utc':datetime.now(timezone.utc).isoformat(),'orders_enabled':False})


if __name__=='__main__':main()
