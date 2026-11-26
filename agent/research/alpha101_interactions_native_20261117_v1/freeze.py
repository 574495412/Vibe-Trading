"""Freeze six explicit source-interaction hypotheses before real snapshots."""
from datetime import datetime,timezone
from pathlib import Path
import shutil
from common import HERE,ROOT,read,save,sha
RESEARCH=HERE.parent

def main():
 assert not(HERE/'protocol.json').exists()and not(HERE/'runtime').exists()
 old=read(RESEARCH/'alpha101_conditional_native_20261117_v1/protocol.json');s=read(HERE/'source_formula_admission.json');reuse=read(HERE/'source_reuse.json')
 assert reuse['native_doc_reads']==6 and '65 passed'in(HERE/'tests.log').read_text()
 p={k:v for k,v in old.items()if k not in ['factors','source_signs','native_support','local_differences','source_cohort','prior_failures','version','source_authority','paper_method_pages','native_doc_reads','source_holding_boundary','frozen_at','formulas','multiple_testing','source_no_rescue','predictive_calls','web_metadata_lookups']}
 p.update(frozen_at=datetime.now(timezone.utc).isoformat(),version=HERE.name,factors=s['factors'],source_signs=[1]*6,native_support=s['native_support'],formulas=s['formulas'],source_authority=s['primary'],native_doc_reads=6,paper_method_pages=reuse['paper_pages'],source_holding_boundary=s['source_horizon'],
  source_cohort='Original495;complete declaredsource/OHLCvalid/unit-support cohort BEFORE every nested crosssectionalrank,originaleligibilityafter;no extra tickers',
  local_differences=['Fixed2022US495 versus originalbroaduniverse,nominal reconstructedOHLC/sharevolume;excludingallcashdividends',s['native_conventions'],'Paper/native021and043 not faultytextbookexecutable;007nativepercentileTsRank not rawtextbookranks;all conflicts fixed beforeoutputs',s['source_horizon'],'Historicalproviderfirstseen uncertified;repeatedwindow not independentOOS'],
  prior_failures='All previous006/012/026,023/024/060,013/040/053/exact013,001/009/046 remainfrozen;no economicretests',
  predictive_calls='6factors*2horizons*2policies*3splits=72ifsupport;monthlysecondary not a horizonrescue',
  multiple_testing='Six fixedpredeclared candidates withprimaryall/halves gates;not six independentacceptedalphas;retainfullfamily',web_primary_paper_lookups=1,
  source_no_rescue='Do not switch normalizations,sourcebranches/warmups/signs/periods/costs afteroutcomes',
  conditional_accounts='Only independentlyverified native source arithmetic plusprimaryall/halves+dedup pass:75%latest original monthlybaseline rank+25%candidate rank;missingusesoriginal;nextopen every5session/drop1/originalmonthlybudget;standard/stress,matchedcalendar baseline and originalbaselinecontrols')
 for value in p['inputs'].values():assert sha(value['path'])==value['sha256'],value['path']
 save(HERE/'protocol.json',p)
 save(HERE/'independent_audit_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),before_actual_outcomes=True,absolute_error_tolerances={n:1e-12 for n in p['factors']},
  source_arithmetic='mathfsum rolling means,complete suffixes,averagepercentileranks,signed1e-12safe_divzeroUNKNOWN,sourcepiecewise;no nativehelpers imported',
  rank_ties='Use mathematicallyequal scalar values as equal;numericalrank differences fail scoreverification andblockfunded admission;no ex-post tolerance relaxation',
  input_proof='Re-read original nominalParquet andsourcevolume,unit events,originalasofeligibility;fullcellcomparisons',source_literal_differences='Disclose nativeEPSversusliteral021volume/adv20 and101denominator differences separately;normalizationpredeclared',IC_max_error=1e-12,group_index_max_error=1e-11))
 owners=[ROOT/'agent/backtest/loaders'/n for n in ['alpha101_inputs.py','next_month_price_labels.py']]+[ROOT/'agent/src/factors'/n for n in ['base.py','registry.py','factor_analysis_core.py']]
 owners += [ROOT/'agent/src/factors/zoo/alpha101'/('alpha_'+n.split('_')[-1]+'.py')for n in p['factors']]
 owners += [ROOT/'agent/src/tools'/n for n in ['doc_reader_tool.py','factor_analysis_tool.py','sdm_register_tool.py','sdm_status_tool.py']]
 owners += [ROOT/'agent/tests/test_alpha101_interactions_inputs.py']+list(HERE.glob('*.py'))
 inputs=[HERE/n for n in ['protocol.json','execution_prestate.json','source_formula_admission.json','source_reuse.json','native_doc_readback.json','tests.log','independent_audit_plan.json']]+[x for x in (HERE/'references').glob('*')if x.is_file()]
 for path in owners:
  target=HERE/'owner_sources'/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
 save(HERE/'implementation_freeze.json',dict(at=datetime.now(timezone.utc).isoformat(),before_actual_snapshots_and_outcomes=True,files={str(x):sha(x)for x in owners},input_hashes={**{str(x):sha(x)for x in inputs},**{v['path']:v['sha256']for v in p['inputs'].values()}}))
 print('INTERACTIONS_FROZEN',6,len(owners),flush=True)

if __name__=='__main__':main()
