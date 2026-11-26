"""Freeze source math, official owner versions and conditional account contract."""
from datetime import datetime,timezone
from pathlib import Path
import shutil
from common import HERE, ROOT, read, save, sha
RESEARCH=HERE.parent

def main():
 assert not(HERE/'implementation_freeze.json').exists()and not(HERE/'runtime').exists()
 old=read(RESEARCH/'alpha101_volume_range_native_20261117_v1/protocol.json')
 source=read(HERE/'source_formula_admission.json');reuse=read(HERE/'source_reuse.json')
 assert reuse['native_doc_reads']==7 and '39 passed'in(HERE/'tests.log').read_text()
 names=['alpha101_001','alpha101_009','alpha101_046'];support={n:{'close':span}for n,span in zip(names,[25,6,21],strict=True)}
 p={k:v for k,v in old.items()if k not in ['factors','source_signs','native_support','local_differences','source_cohort','prior_failures','version','source_authority','paper_method_pages','native_doc_reads','source_holding_boundary','frozen_at']}
 p.update(frozen_at=datetime.now(timezone.utc).isoformat(),version=HERE.name,factors=names,source_signs=[1,1,1],native_support=support,
  formulas=source['formulas'],source_authority=source['primary'],native_doc_reads=7,paper_method_pages=reuse['paper_pages'],
  source_cohort='Originalfixed495 with all currentOHLCvalid andcomplete25/6/21close observations,no cachedunitboundary in respectiveformation span;currentcompletecohort before001rank,originaleligibilityafter',
  local_differences=['Fixed2022US495 versus original broaduniverse;nominal reconstructedOHLC and excluding cashdividends',source['native_conventions'],
   'Paper/native001 and046ratherthan incorrectPacktactualcode;all sourceconflicts retained',
   'Current cohort used for001 snapshot rank;pastintermediatecrosssections not released as pastknownscores',
   source['source_horizon'],'Current provider history/firstseenuncertified;repeatedwindow not independentOOS'],
  prior_failures='006/012/026,023/024/060,013/040/053/exact013 remain sealed;none retuned or economically retested',
  source_holding_boundary=source['source_horizon'],new_Registry_definitions=0,
  predictive_calls='3factors*2horizons*2policies*3splits=36 ifsupport;secondarymonthly cannot rescue primary5failures',
  multiple_testing='Three predeclared fixed-source candidates withall/halves gate,not three independentacceptedalphas;family evidence retained evenifno accounts',
  disk_floor_bytes=300*1024**2,new_direct_source_HTTP=0,web_metadata_lookups=1,
  source_no_rescue='Do not switch to Packtwrongbranches/tie convention or alter5sessioncadence afterresults')
 for value in p['inputs'].values():assert sha(value['path'])==value['sha256'],value['path']
 if (HERE/'protocol.json').exists():
  original=read(HERE/'protocol.json');assert {k:v for k,v in original.items()if k!='frozen_at'}=={k:v for k,v in p.items()if k!='frozen_at'}
  p=original
 else:save(HERE/'protocol.json',p)
 save(HERE/'independent_audit_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),before_actual_outcomes=True,
   source_score_tolerances={'alpha101_001':0,'alpha101_009':0,'alpha101_046':1e-12},independent_IC_max_error=1e-12,independent_group_index_max_error=1e-11,
   inputs='Re-read original nominal parquet,exactquote/volume/unitaxes;fullsourceunit/support masks independently rebuilt',
   formulas='Scalar source definition;sampleSD using math.fsum,latestargmaxtie,averagecrosssectional ranks;no new loader/Registryhelpercalls',
   funded_return_evidence='Native accounts/realbench only;ifnonepass then nullCAGR/DD'))
 owners=[ROOT/'agent/backtest/loaders'/n for n in ['alpha101_inputs.py','next_month_price_labels.py']]
 owners += [ROOT/'agent/src/factors'/n for n in ['base.py','registry.py','factor_analysis_core.py']]
 owners += [ROOT/'agent/src/factors/zoo/alpha101'/f'alpha_{i}.py'for i in ['001','009','046']]
 owners += [ROOT/'agent/src/tools'/n for n in ['doc_reader_tool.py','factor_analysis_tool.py','sdm_register_tool.py','sdm_status_tool.py']]
 owners += [ROOT/'agent/tests/test_alpha101_conditional_inputs.py']+list(HERE.glob('*.py'))
 inputs=[HERE/'protocol.json',HERE/'execution_prestate.json',HERE/'source_formula_admission.json',HERE/'source_reuse.json',HERE/'native_doc_readback.json',HERE/'tests.log',HERE/'independent_audit_plan.json']+[f for f in (HERE/'references').glob('*')if f.is_file()]
 for path in owners:
  archive=HERE/'owner_sources_final'/path.relative_to(ROOT);archive.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,archive)
 save(HERE/'implementation_freeze.json',dict(at=datetime.now(timezone.utc).isoformat(),before_actual_snapshots_and_outcomes=True,
   files={str(p):sha(p)for p in owners},input_hashes={**{str(p):sha(p)for p in inputs},**{v['path']:v['sha256']for v in p['inputs'].values()}},raw_input_hashes={v['path']:v['sha256']for v in p['inputs'].values()}))
 print('CONDITIONAL_FROZEN',len(names),len(owners),flush=True)

if __name__=='__main__':main()
