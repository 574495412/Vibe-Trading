"""Execute the frozen native input owner;no factor/forward label/account here."""
from datetime import datetime,timezone
from pathlib import Path
import pandas as pd
from common import HERE,ROOT,read,save,sha
from backtest.loaders.sec_insider_patterns import admitted_pattern_history,annual_actor_states,window_buyer_counts

def main():
 prior=HERE.parent/'us_insider_inputs_native_20261112_v1';plan=read(HERE/'input_protocol.json')
 captures=read(HERE/'capture_2019_receipts.json')+read(prior/'warmup_receipts.json')+read(prior/'archive_receipts.json')
 expected=[f'{y}q{q}' for y in range(2019,2027) for q in range(1,5) if y<2026 or q<=3]
 assert len(captures)==31 and all(r['status']=='CAPTURED' for r in captures)
 paths=[Path(r['receipt']['path']) for r in captures]
 members_path=HERE.parent/'sue_native_20261106_v1/protocol.json';members=read(members_path)['issuer_members']
 prepared_path=HERE.parent/'clenow_pxd_completion_native_20261112_v1/runtime/inputs_recent/prepared.json';prepared=read(prepared_path)
 dependencies={**plan['dependencies'],**{str(p):sha(p) for p in paths+[members_path,prepared_path,Path(__file__),ROOT/'agent/backtest/loaders/sec_insider_patterns.py',ROOT/'agent/tests/test_sec_insider_patterns.py',HERE/'input_protocol.json']}}
 for p,h in plan['dependencies'].items():assert sha(p)==h,p
 assert not (HERE/'pattern_audit_plan.json').exists()
 save(HERE/'pattern_audit_plan.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_new_actor_state_and_count_values=True,expected_quarters=expected,dependencies=dependencies))
 family=admitted_pattern_history(paths,expected_quarters=expected);print('ADMITTED_COMBINED_FAMILY',family['counts'],flush=True)
 family['events'].to_parquet(HERE/'runtime/pattern_events.parquet',index=False);family['amendments'].to_parquet(HERE/'runtime/pattern_amendments.parquet',index=False)
 save(HERE/'family_summary.json',dict(counts=family['counts'],coverage_start=str(family['coverage_start'].date()),coverage_end=str(family['coverage_end'].date()),provenance=family['provenance'],global_source_keys_unique=True,transaction_join_not_multiplied=True,prices_and_money_not_used=True))
 states=annual_actor_states(family,years=plan['classification_years']);states.to_parquet(HERE/'runtime/actor_states.parquet',index=False)
 print('CLASSIFIED_ANNUAL_STATES',states.groupby(['year','status']).size().to_dict(),flush=True)
 values,windows=window_buyer_counts(family,states,issuers=sorted(members),decisions=prepared['markets']['US']['calendars']['monthly']['decisions']);values.to_parquet(HERE/'runtime/issuer_counts.parquet',index=False)
 summary=dict(native_family_counts=family['counts'],annual_states=len(states),annual_state_counts=[dict(year=int(y),status=s,rows=int(n)) for (y,s),n in states.groupby(['year','status']).size().items()],windows=windows,issuer_cells=len(values),known_issuer_cells=int(values.nonroutine_buyers.notna().sum()),positive_nonroutine_cells=int(values.nonroutine_buyers.gt(0).sum()),positive_all_classified_cells=int(values.classified_buyers.gt(0).sum()),uncertainty_counts={str(k):int(v) for k,v in values.uncertainty.value_counts().items()},registered_factors=0,factor_diagnostics=0,native_accounts=0,goal_complete=False,production_eligible=False)
 save(HERE/'pattern_input_summary.json',summary);print('PATTERN_INPUTS_COMPLETE',summary['issuer_cells'],summary['known_issuer_cells'],summary['positive_nonroutine_cells'],flush=True)

if __name__=='__main__':main()
