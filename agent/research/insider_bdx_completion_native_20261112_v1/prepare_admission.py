"""One sourced config event; preserve the already frozen factor and quote inputs."""
from pathlib import Path
from copy import deepcopy
from datetime import datetime,timezone
from fractions import Fraction
from zoneinfo import ZoneInfo
import re,os,shutil
import pandas as pd
import yaml
from bs4 import BeautifulSoup
from common import HERE,ROOT,read,save,sha
from backtest.engines.stock_distribution_cil import validate_stock_distribution_cil

def text(path):return ' '.join(BeautifulSoup(Path(path).read_bytes(),'html.parser').get_text(' ',strip=True).split())
def main():
 old=HERE.parent/'us_insider_patterns_native_20261112_v1';prior=read(old/'results.json');assert len(prior['failed_accounts'])==2
 assert '93 passed' in (HERE/'tests.log').read_text()
 receipt=read(HERE/'source_receipts.json');sources={Path(r['path']).name:r for r in receipt}
 for row in receipt:assert row['status']==200 and sha(row['path'])==row['sha256']
 fractional=read(HERE/'fraction_terms_receipt.json');assert fractional['status']==200 and sha(fractional['path'])==fractional['sha256']
 index=sources['sec_index.html'];document=sources['sec_completion.html'];ix=text(index['path']);body=text(document['path']);fraction_body=text(fractional['path'])
 acc='0001193125-26-042827';assert acc in ix
 matched=re.search(r'Accepted (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)',ix);assert matched
 accepted_local=datetime.strptime(matched[1],'%Y-%m-%d %H:%M:%S').replace(tzinfo=ZoneInfo('America/New_York'))
 sub=read(sources['sec_submissions.json']['path'])['filings']['recent'];i=sub['accessionNumber'].index(acc)
 accepted=datetime.fromisoformat(sub['acceptanceDateTime'][i].replace('Z','+00:00'));assert accepted==accepted_local
 assert sub['form'][i]=='8-K' and sub['primaryDocument'][i]=='d104936d8k.htm' and accepted_local.strftime('%Y-%m-%d %H:%M:%S')=='2026-02-09 16:18:11'
 assert all(s in body for s in ['consummated','February 9, 2026','February 5, 2026','one share of SpinCo','0.135343148384084'])
 assert 'cash in lieu of any fractional shares of Waters common stock' in fraction_body
 notice=Path(sources['issuer_due_bills.pdf']['path']);notice_text=notice.with_suffix('.txt');notice_body=' '.join(notice_text.read_text().split())
 assert all(s in notice_body for s in ['January 27, 2026','February 5, 2026','due bills','first trading day following the closing','same number of shares of BD'])
 ratio=Fraction('0.135343148384084');stamp=accepted.isoformat()
 event=dict(symbol='BDX.US',child='WAT.US',kind='distribution',date='2026-02-10',legal_date='2026-02-09',record_date='2026-02-05',
  parent_retained=True,entitlement_close_date='2026-02-09',due_bill_start='2026-02-05',due_bill_end='2026-02-09',
  entitlement_basis='prior_cum_distribution_close_with_due_bills',due_bill_source=sources['issuer_due_bills.pdf']['url'],due_bill_notice_publication_date='2026-01-27',
  due_bill_notice_available_at='2026-01-28T05:59:59.999Z',due_bill_notice_availability_basis='publication_date_eod_plus_one_hour',due_bill_notice_sha256=sources['issuer_due_bills.pdf']['sha256'],
  amount=0.,ratio=float(ratio),stock_ratio_numerator=ratio.numerator,stock_ratio_denominator=ratio.denominator,us_stock_distribution_cil_contract=True,
  cash_fraction_source=fractional['url'],cash_fraction_policy='cash_in_lieu_unknown_unpaid',actual_cash_amount=None,fractional_proceeds_known=False,
  cash_entitlement_id='BDX.US-2026-02-10-WAT-distribution-CIL',cash_currency='USD',pay_date=None,payment_status='unconfirmed',completion_confirmed=True,
  source=document['url'],completion_source=document['url'],stock_entitlement_source=document['url'],availability_source=index['url'],
  availability_model='Exact SEC acceptance corroborated by index and UTC submissions;not historical first-seen/custody. Due-bill date-only notice conservatively modeled as NewYorkEOD+1h.',
  completion_availability_basis='sec_acceptance_exact',completion_sec_accession=acc,completion_sec_accepted_at=stamp,completion_clock_sha256=index['sha256'],
  completion_published_at=stamp,completion_available_at=stamp,stock_delivery_model='effective_session_then_native_liquidation',broker_delivery_certified=False)
 validate_stock_distribution_cil(event,us_cash_account=True,whole_shares=True);save(HERE/'admitted_event.json',event)
 prep=deepcopy(read(old/'runtime/inputs_checked/prepared.json'));item=prep['markets']['US'];base=read(item['base_config']);before=deepcopy(base)
 ix=[i for i,e in enumerate(base['us_corporate_actions']) if e['symbol']=='BDX.US' and e['date']=='2026-02-10'];assert len(ix)==1 and base['us_corporate_actions'][ix[0]]['kind']=='unsupported'
 original_event=deepcopy(base['us_corporate_actions'][ix[0]]);base['us_corporate_actions'][ix[0]]=event
 check=deepcopy(base);check['us_corporate_actions'][ix[0]]=original_event;assert check==before
 sessions=pd.DatetimeIndex(base['us_settlement_dates']);assert str(sessions[sessions>pd.Timestamp('2026-02-09')][0].date())==event['date']
 out=HERE/'runtime/inputs_reconciled';out.mkdir();quotes=out/'quotes';quotes.mkdir();bridge=yaml.safe_load(Path(item['bridge']).read_text());links=[]
 for e in bridge['sources']:
  p=Path(e['path']);assert sha(p)==item['input_hashes'][str(p)];dest=quotes/p.name;os.link(p,dest);assert sha(p)==sha(dest)
  links.append(dict(source=str(p),path=str(dest),sha256=sha(dest)));e['path']=str(dest)
 for symbol in ['BDX.US','WAT.US']:
  p=quotes/(symbol+'.csv');frame=pd.read_csv(p,index_col=0);assert event['date'] in frame.index
 (out/'data_bridge.yaml').write_text(yaml.safe_dump(bridge,sort_keys=False));save(out/'base_config.json',base)
 for name in ['budget_schedule.csv','factor_receipts.json','baseline.csv','pattern_source.csv','all_buyers.csv','blend.csv','input_verification.json']:
  shutil.copyfile(old/'runtime/inputs_checked'/name,out/name)
 for field,name in [('bridge','data_bridge.yaml'),('base_config','base_config.json'),('budget_path','budget_schedule.csv')]:
  p=out/name;item[field]=str(p);item[{'bridge':'bridge_sha256','base_config':'base_config_sha256','budget_path':'budget_sha256'}[field]]=sha(p)
 item['input_hashes']={e['path']:sha(e['path']) for e in bridge['sources']}
 # Prior dependencies resolve to exact archived source versions when native
 # integration changes their current owner. Keep both old and current sources.
 manifest=read(old/'evidence_manifest.json');byhash={};resolved={};versions=[]
 for p,h in {**manifest['files'],**manifest['dependencies']}.items():byhash.setdefault(h,[]).append(p)
 for p,h in prep['source_and_input_hashes'].items():
  if Path(p).exists() and sha(p)==h:resolved[p]=h
  else:
   version=next((candidate for candidate in byhash[h] if Path(candidate).exists() and sha(candidate)==h),None);assert version,('Missing exact archived version',p,h)
   resolved[version]=h;versions.append(dict(original_path=p,sha256=h,exact_archive=version))
 protocol=deepcopy(read(old/'protocol.json'));protocol.update(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),before_new_native_results=True,
  reused_factor_diagnostics=True,new_factor_analysis_calls=0,old_protocol_sha256=sha(old/'protocol.json'),
  primary_question='Complete unchanged frozen insider-pattern accounts after single sourced BDXparent-retaining distribution admission;old predictions/economics/UNKNOWN retained',
  native_extension='Opt-in native parent-retaining whole-stock distribution and unknown fractional cash;legacy paths unchanged',new_event_requests='Single actually-held BDXdistribution source contract;no dividend or new-price collection')
 protocol['limitations']+=['BDXwholechild delivery at exdate and next-session sale are modeled,not broker custody','BDXfractional cash amount/payment unknown;zero scenario remains unspendable','Due-bill notice dateNYEOD+1h and current-vintageSECmetadata do not certify historical dissemination','Parent cost basis retained and incremental delivered child basis0 is a research book convention,not tax allocation','No new factor evaluation;original predictive rejection remains unchanged']
 deps={**resolved}
 for p in [old/'protocol.json',old/'results.json',old/'evidence_manifest.json',HERE/'source_receipts.json',HERE/'fraction_terms_receipt.json',HERE/'admitted_event.json',notice_text]+[Path(r['path']) for r in receipt]+[Path(fractional['path'])]:deps[str(p)]=sha(p)
 protocol['inputs']=deps;save(HERE/'protocol.json',protocol);save(out/'protocol.json',protocol);save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_new_native_accounts=True,all_strategy_parameters_and_inputs_unchanged=True))
 owners=[ROOT/p for p in ['agent/backtest/engines/us_cash_account.py','agent/backtest/engines/base.py','agent/backtest/engines/stock_distribution_cil.py','agent/backtest/engines/stock_merger_cil.py','agent/tests/test_stock_distribution_cil.py','agent/tests/test_stock_merger_cil.py','agent/tests/test_stock_merger_sec_clock.py']]+[HERE/p for p in ['prepare_admission.py','run_native.py','signal_engine.py','audit_cash.py','target_audit.py']]
 implementation={str(p):sha(p) for p in owners};save(HERE/'implementation_freeze.json',dict(before_native_accounts=True,source_hashes=implementation))
 prep.update(protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes={**deps,**implementation});save(out/'prepared.json',prep)
 item['prior_run']=next(a['run_dir'] for a in prior['accounts'] if a['policy']=='baseline' and a['cost']=='standard');save(out/'prepared.json',prep)
 save(HERE/'source_version_archives.json',versions)
 save(HERE/'screen_summary.json',dict(calls=0,reused_native_diagnostic_calls=15,diagnostic_results=read(old/'screen_summary.json')['diagnostic_results'],input_verification=read(old/'screen_summary.json')['input_verification'],old_predictive_rejection_retained=True))
 save(HERE/'input_admission_verification.json',dict(single_config_event_replaced=True,all_other_config_fields_exact=True,unchanged_original_event=original_event,unchanged_quote_files=len(links),links=links,all_scores_budgets_calendars_and_eligibility_unchanged=True,exact_SEC_index_and_submissions_clock_agree=True,due_bill_close_instead_of_record_snapshot=True,parent_retained_not_price_factor_split=True,custody_and_fractional_cash_receipt_unverified=True,prior_dependency_source_versions=versions))
 print('ADMITTED_BDX_NATIVE_DISTRIBUTION',len(links),'unchanged quote/feature inputs;no new factor diagnostics',flush=True)
if __name__=='__main__':main()
