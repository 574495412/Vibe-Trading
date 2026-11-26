from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urljoin
import shutil,requests
from bs4 import BeautifulSoup
from capture_sources import HERE,ROOT,save,sha,read

def main():
 assert not(HERE/'protocol.json').exists()
 receipts={r['name']:r for r in read(HERE/'source_receipts.json')}
 for key in ['qc_docs','cftc_index','cftc_announcements','cftc_schedule']:
  r=receipts[key];assert r['status']==200 and r['complete']and sha(r['path'])==r['sha256']
 parent=HERE.parent/'hrp_allocation_native_20261113_v1/runtime/inputs_recent/prepared.json'
 baseline=HERE.parent/'us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv'
 old=HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json'
 p=dict(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),before_any_positions_download_or_states_accounts=True,
  cohorts={'recent':dict(market='US',prepared_input='recent_prepared',score_policy='baseline',budget=1.0,top_k=10,start='2023-04-03',end='2026-09-30',capital=10000,replay_split='2025-01-01',decisions=42,policies=['cot_switch','full_control'])},
  policies={'cot_switch':'Legacy futures-only 13874A noncommercial long-minus-short<0 =>0.5budget;>0=>1;zero/missing/stale/unsupported=>originaladaptive;originalstock scores andmonthlyTop10/drop1 unchanged',
   'full_control':'Same directional-known mask budget1.0; unknown originaladaptive;exposurecontrol only'},
  source_definition='Current QuantConnect CFTC documentation classic example:noncommercialnet>0 longSPY,net<0 shortSPY. No source profitability claim. Local cash-only adapter uses0.5/1 stockbasket budget rather thanSPY+1/-1.',
  data_contract=dict(report='CFTC Legacy FuturesOnly,not TFF/futuresandoptions',contract_code='13874A',
   market_name_contains='E-MINI S&P 500',units='contracts',net='NonComm_Positions_Long_All minus NonComm_Positions_Short_All;spreadingexcluded',years=[2022,2023,2024,2025,2026],
   merged_micro_consolidated_code='13874+not substituted',first_last='Raw source may include later dates; native arithmetic/validation restricted to decision cutoff;future additions cannot alter older outputs'),
  availability=dict(normal='Modeled conservative report-date+10calendardays at15:30America/New_York+1h;not exact historical release certificate. CFTC normal3day schedule can shift1-2days;oneextraweekbuffer retained.',
   special='All2025shutdown source tables parsed by reportdate;use maximumannounced newpublicationday across schedules,wholeNYdayupperbound+1h.2023ION originalplannedFriday-3days reportdate pairedwith datedactual announcement;max withnormalbuffer.',
   snapshots='Use latestreportbyasofdatewhosemodeledavailable_at<=decisionactualXNYSclose;no future publication or later-than21calendarday reportage. Unknown/nonfinite/zero latest report doesnotfallbackolderknown.',
   limitations='CFTC says historical release-date list unavailable beyond13months. Current yearZIPshaveuncertifiedoriginalvintages/revisions/firstdelivery;conservativebounds are research assumptions,notcertification.'),
  minimum_support=dict(known_decisions_gte=36,hot_decisions_gte=3,cool_decisions_gte=3,rationale='Atleast36of42full-windowstates and3eachsignbefore positions;countsarenotindependentepisodes'),
  costs=['standard','stress'],claim_scenarios=['zero'],native_account_horizons=['monthly'],replacement_limit=1,policy_overrides={},factor_ids=[],
  references=[receipts[k]['url']for k in ['qc_docs','cftc_index','cftc_announcements','cftc_schedule']],
  primary_question='Does the frozen source-sign CFTC positioning state improve originalstockcash portfolio versus original andsameavailabilityfullexposure controls?',
  parent_prepared=str(parent),quote_storage_seed=str(HERE.parent/'eg_allocation_native_20261116_v1/runtime/accounts_v1/runs/autopilot_488245cbc96f'),
  storage=dict(minimum_free_bytes=300*1024**2,max_source_zip_bytes=8*1024**2,max_uncompressed_member_bytes=64*1024**2,quote_storage='SHAverifiedsealedseed;onlypostrunhardlinkmatchingclosedquotes;neverprelinkwriter'),
  user_target=dict(calendar_cagr_gte=.5,max_drawdown_gte=-.25,primary_cost='standard'),return_basis='net_price_return_excluding_all_cash_dividends',
  account_contract=dict(USD=10000,start='2023-04-03',end='2026-09-30',universe='fixed2022US495+8execution successors',leverage=False,whole_shares=True,settlement='originalnativecash',fee=.003,min_fee_USD=1,slippage=.001,stress='allcoststimes2',cash_dividends='all excluded'),
  limitations=['Sourcecurrentteachingexampleisnotaprofitablereplicatedpaperororiginal2020QCenvironment','Localmonthlybasket/cashbudget/lagdiffersfromsourceSPYdaily+1/-1','Modeledpublicationboundsandcurrentarchivevintagesnotcertifiedhistoricalfirstseen','2025shutdown/2023IONspecialsareexplicitandoldnewtableuncertaintystaysconservative','Repeatedlyobservedequitywindow,notindependentOOS','No newequityquotes/SEC/dividend/corporateactionrequests'],
  inputs={str(q):sha(q)for q in [parent,baseline,old]}|{r['path']:r['sha256']for k,r in receipts.items()if k in ['qc_docs','cftc_index','cftc_announcements','cftc_schedule']},
  no_rescue='Noreverse/threshold/lag/classsupport/budget/field/report/contractcode/cost/window/returnbasisrescueafterstates. Inputfail=>0accounts/benches/nullreturns;otherwise4nativeaccountswithactualbench.',
  native_accounts_planned=4,new_registry_definitions=0,native_factor_analysis_calls=0,new_market_requests=0,new_dividend_requests=0,new_corporate_action_requests=0,
  independent_oos=False,production_eligible=False,goal_complete=False,orders=0,services_changed=False,
  github_source_status='APIcommitlookup403preserved/noretry;currentofficialQCdocumentationpinnedbyrawHTMLSHA,notacommitpinnedGitHubsourceorverifiedhistoricalversion')
 save(HERE/'protocol.json',p)
 index=BeautifulSoup(Path(receipts['cftc_index']['path']).read_bytes(),'html.parser');plan=[]
 for year in p['data_contract']['years']:
  path=f'/files/dea/history/deacot{year}.zip'
  anchors=[a for a in index.select('a[href]')if a['href']==path]
  assert len(anchors)==1,(year,len(anchors))
  plan.append(dict(year=year,url=urljoin('https://www.cftc.gov',path)))
 save(HERE/'download_plan.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),protocol_sha256=sha(HERE/'protocol.json'),files=plan,retries=0))
 out=HERE/'references/positions';out.mkdir();records=[]
 for item in plan:
  assert shutil.disk_usage(HERE).free>=p['storage']['minimum_free_bytes']
  r=dict(**item,requested_at=datetime.now(timezone.utc).isoformat());body=b''
  try:
   response=requests.get(item['url'],timeout=40,stream=True);r.update(status=response.status_code,final_url=response.url)
   for part in response.iter_content(65536):
    body+=part
    if len(body)>p['storage']['max_source_zip_bytes']:raise ValueError('SourceZIPbound')
   path=out/f"deacot{item['year']}.zip";path.write_bytes(body)
   r.update(path=str(path),sha256=sha(path),bytes=len(body),zip_signature=body.startswith(b'PK\x03\x04'),complete=True)
  except Exception as e:r.update(complete=False,error=repr(e))
  records.append(r);save(HERE/'download_receipts.json',records);print('ZIP',item['year'],r.get('status'),r.get('bytes'),r.get('zip_signature'),flush=True)
 save(HERE/'download_complete.json',dict(status='terminal',requests=len(records),financialstatesrun=False))

if __name__=='__main__':main()
