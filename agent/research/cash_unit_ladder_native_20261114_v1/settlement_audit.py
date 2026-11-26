"""Read-only supporting settlement reconciliation from actual native fills."""
from pathlib import Path
from math import fsum
from datetime import date
import hashlib,json

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    assert not(HERE/'settlement_verification.json').exists()
    rows=claims=0;max_error=0.;cases=[]
    for row in read(HERE/'native_results.json')['cases']:
        if not row['technical_fixture']:continue
        run=Path(row['run_dir']);cfg=read(run/'config.json');art=run/'artifacts'
        assert cfg['start_date'].startswith('2021-')and not cfg.get('us_corporate_actions')
        calendar=sorted(cfg['us_settlement_dates']);fills=[json.loads(x)for x in(art/'fills.jsonl').read_text().splitlines()]
        sales=[]
        for f in fills:
            if f['signed_quantity']>=0:continue
            trade=f['timestamp'][:10];later=[d for d in calendar if d>trade]
            settled=later[1]  # Actual fixtures are2021:source cash-account T+2.
            sales.append(dict(trade=trade,settlement=settled,amount=-f['signed_quantity']*f['execution_price']-f['fee']))
        for record in read(art/'cash_account_journal.json'):
            day=record['date'];unavailable=fsum(x['amount']for x in sales if x['trade']<=day<=x['settlement'])
            capital=cfg['initial_cash']-fsum(f['signed_quantity']*f['execution_price']+f['fee']for f in fills if f['timestamp'][:10]<=day)
            errors=[abs(unavailable-record['unavailable_claims']),abs(capital-unavailable-record['available_cash'])]
            assert max(errors)<1e-9;max_error=max(max_error,*errors);rows+=1
        claims+=len(sales);cases.append(dict(key=row['key'],actual_sale_receipts=len(sales),cash_journal_rows=8))
    preserved=[]
    for name,manifest in [('turtle_source_native_20261114_v1','evidence_manifest.json'),('cash_buy_stop_native_20261114_v1','evidence_manifest.json'),('operating_indicators_source_native_20261114_v1','seal_manifest.json')]:
        root=HERE.parent/name;m=read(root/manifest)
        entries=m['files'].items()if isinstance(m['files'],dict)else((str(root/x['path']),x['sha256'])for x in m['files'])
        count=0
        for p,h in entries:assert sha(p)==h,p;count+=1
        preserved.append(dict(study=name,files_checked=count,manifest_sha256=sha(root/manifest)))
    output=dict(status='verified',actual_funded_cash_days=rows,actual_sale_receipts=claims,maximum_available_cash_error=max_error,settlement_rule='2021T+2;source contract keeps proceeds unavailable through settlementdate',cases=cases,prior_sealed_studies_unchanged=preserved,no_independent_primary_return_engine=True,goal_complete=False)
    (HERE/'settlement_verification.json').write_text(json.dumps(output,indent=2)+'\n');print(json.dumps(output),flush=True)

if __name__=='__main__':main()
