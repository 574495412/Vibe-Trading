"""Freeze the source, native implementation and unchanged funded contract."""
from datetime import datetime,timezone
from pathlib import Path
import shutil
from common import HERE,ROOT,read,save,sha

def main():
 assert not(HERE/'protocol.json').exists()and not(HERE/'runtime').exists()
 old=read(HERE.parent/'gross_profitability_source_native_20261117_v1/protocol.json')
 inputs={k:v for k,v in old['inputs'].items()if k not in ['classifications','header_receipt','peers']}
 peers=HERE.parent/'gross_profitability_source_native_20261117_v1/runtime/deduplication.json';inputs['peers']=dict(path=str(peers),sha256=sha(peers))
 for value in inputs.values():assert sha(value['path'])==value['sha256']
 assert '49 passed, 135 warnings'in(HERE/'tests_v2.log').read_text()
 source=read(HERE/'source_admission.json');assert source['sign']==-1 and source['native_DocReader_calls']==5
 p=dict(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),before_real_new_investment_inputs_FA=True,head=old['head'],project_version=old['project_version'],factor_id='core_neg_ppe_inventory_investment_1y',
  source_url='https://github.com/OpenSourceAP/CrossSection/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/InvestPPEInv.py',
  source_formula='negative((GrossPPE_t-GrossPPE_lag12)+(Inventory_t-Inventory_lag12))/Assets_lag12',
  source_hold='SignalDocPortfolioPeriod1,StartMonth6,EW/tail.3;OPcomplex3x3not sourcecode/localportfolio replication',
  source_differences=['Latest SEC10K/A exactaccession/form/filed/year-end/USDpoints;not Compustat andnot currentfilingcomparative amounts',
   'LiteralPropertyPlantAndEquipmentGross/InventoryNet/Assets;no netPPE,cashcapex,component sum,missingzero or oldreportfallback',
   'Realreportedzero/signedPPEinventory retained;finitepositive laggedAssets is explicitlocalguard;source excludesonlyzero',
   'Acceptance+1h,actualXNYSclose/550daymaximumavailability age;no annualrevenue/SGA/flow-durationneededforstockbalances',
   '54complete monthlyasof snapshots2022Mar..2026Aug;exact12calendarmonth lagsnotrowshift;original42decisions',
   'Sourceinvestmentlevel change differs frompriorreportedcashcapexgrowth/Inventory-onlychange/assetgrowth;notrescueofthosefailedmethods',
   'MonthlynextactualXNYSmonthend price-only labels19..23sessions;metadata21describesscale,notexact21dayholding',
   'Currentarchives nothistoricalfirstseen/revisionhistory;fixed2022cohort/repeatedwindow not independentOOS'],
  inputs=inputs,source_sec_freeze_sha256=sha(HERE/'sec_source_freeze.json'),
  source_contract='Literal same selectedannual pointidentities forcurrent/priorasof snapshots;onlyfive formula fieldsrequired,currentAssets diagnosticnot extraadmissiongate',
  fixed_window=old['fixed_window'],prediction=old['prediction'],gate=old['gate'],
  causal='495rawissuer futurefacts change/truncateandfuturemetadata truncate at2024Dec31;nativeCalendar+Registryfuture/truncationprefix7/21/35',
  conditional_accounts='Onlysourcecoverage/allpredictive/dedup gates:75%originalbaselinepercentile+25%investmentpercentilewhereknown otherwisebaselinepercentile;availabilityneutral.5same-maskscorecontrol;4nativeaccountsstandard/stress;original2baseline read-only',
  account_contract=old['account_contract'],target=old['target'],
  no_rescue='No postresultsign/literalGrossPPEtag/zero/missing/annualidentity/12monthlag/assetguard/gate/weights/budget/cost/pool/windowchanges;allpriorfailuresretained',
  new_market_SEC_dividend_action_requests=0,new_source_HTTP=2,web_source_lookups=3,orders=0,services_changed=False,goal_complete=False,storage=old['storage'])
 save(HERE/'protocol.json',p)
 save(HERE/'independent_audit_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),before_real_inputs_FA=True,source_selection='Re-readrawmetadata/facts,independentlyselectlatestknownannualandliteralUSDpoints,samefileddate,550day;no new nativeowner imports',
  lag='Exactdecisionmonth-12mapbeforecomputingfivecomponent formula;allsourcefields/NaNstateschecked',factor_max_absolute_error=1e-12,IC_max_error=1e-12,group_index_max_error=1e-12,account_return_source='Actualnativeaccountsandbenchesonly;nullifnotadmitted'))
 owners=[ROOT/'agent/backtest/loaders'/n for n in ['annual_investment_inputs.py','annual_operating_inputs.py','annual_filing_inputs.py','next_month_price_labels.py']]
 owners += [ROOT/'agent/src/factors'/n for n in ['base.py','registry.py','factor_analysis_core.py']]
 owners += [ROOT/'agent/src/factors/zoo/core/neg_ppe_inventory_investment_1y.py',ROOT/'agent/tests/factors/test_core_registry.py',ROOT/'agent/tests/test_annual_investment_inputs.py']
 owners += [ROOT/'agent/src/tools'/n for n in ['factor_analysis_tool.py','sdm_register_tool.py','sdm_status_tool.py','doc_reader_tool.py']]
 owners += [ROOT/'agent/research/reported_shares_inputs_20261105_v1/build.py']+list(HERE.glob('*.py'))
 local=[HERE/n for n in ['protocol.json','sec_source_freeze.json','source_admission.json','source_receipts.json','native_doc_readback.json','execution_prestate.json','independent_audit_plan.json','tests.log','tests_v2.log']]
 local += [x for x in (HERE/'references').glob('*')if x.is_file()]
 for path in owners:
  archive=HERE/'owner_sources'/path.relative_to(ROOT);archive.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,archive)
 save(HERE/'implementation_freeze.json',dict(at=datetime.now(timezone.utc).isoformat(),before_real_snapshots_scores_FA=True,files={str(x):sha(x)for x in owners},inputs={**{str(x):sha(x)for x in local},**{v['path']:v['sha256']for v in inputs.values()}}))
 print('INVESTMENT_FROZEN',len(owners),len(read(HERE/'sec_source_freeze.json')),flush=True)

if __name__=='__main__':main()
