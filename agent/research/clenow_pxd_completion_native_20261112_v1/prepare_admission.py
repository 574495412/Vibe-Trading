"""Admit one sourced material merger;preserve all frozen strategy data/rules."""
from pathlib import Path
from copy import deepcopy
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
import os,re,shutil
import pandas as pd
import yaml
from bs4 import BeautifulSoup
from common import HERE,ROOT,read,save,sha
from backtest.engines.stock_merger_cil import validate_stock_merger_cil

def text(path):return BeautifulSoup(Path(path).read_bytes(),'html.parser').get_text(' ',strip=True)
def main():
 old=HERE.parent/'clenow_portfolio_native_20261112_v1';assert read(old/'results.json')['source_portfolio_economic_verdict']=='UNKNOWN'
 assert '52 passed' in (HERE/'tests.log').read_text()
 receipts=read(HERE/'source_receipts.json');sources={r['path'].rsplit('/',1)[-1]:r for r in receipts}
 for name in ['sec_index.html','sec_completion.html','sec_submissions.json']:
  r=sources[name];assert r['status']==200 and sha(r['path'])==r['sha256']
 terms=read(HERE/'terms_receipt.json');assert terms['status']==200 and sha(terms['path'])==terms['sha256']
 index=HERE/'runtime/reference/sec_index.html';filing=HERE/'runtime/reference/sec_completion.html'
 ix=text(index);body=text(filing);agreement=text(terms['path'])
 acc='0000950103-24-006322';assert acc in ix and '2024-05-03 09:04:23' in ix
 sub=read(HERE/'runtime/reference/sec_submissions.json')['filings']['recent'];i=sub['accessionNumber'].index(acc)
 accepted=datetime.fromisoformat(sub['acceptanceDateTime'][i].replace('Z','+00:00'));assert accepted.astimezone(ZoneInfo('America/New_York')).strftime('%Y-%m-%d %H:%M:%S')=='2024-05-03 09:04:23'
 assert sub['form'][i]=='8-K' and sub['primaryDocument'][i]=='dp210867_8k.htm'
 assert '2.3234' in body and 'May 3, 2024' in body and 'consummated' in body and 'cash proceeds from the sale of fractional shares' in body
 assert 'Excess Shares' in agreement and 'net proceeds' in agreement and 'without interest' in agreement
 clock=sources['sec_index.html'];completion=sources['sec_completion.html']['url'];terms_url=terms['url'];stamp=accepted.isoformat()
 event=dict(symbol='PXD.US',child='XOM.US',kind='merger',date='2024-05-03',legal_date='2024-05-03',last_trade_date='2024-05-02',amount=0.,ratio=2.3234,stock_ratio_numerator=11617,stock_ratio_denominator=5000,us_stock_merger_cil_contract=True,cash_entitlement_id='PXD.US-2024-05-03-agent-CIL',cash_currency='USD',pay_date=None,payment_status='unconfirmed',fractional_proceeds_known=False,actual_cash_amount=None,cash_fraction_policy='agent_sale_unknown_unpaid',completion_confirmed=True,source=completion,completion_source=completion,stock_entitlement_source=completion,cash_fraction_source=terms_url,availability_source=clock['url'],availability_model='Exact completed SEC acceptance,corroborated by original SEC index and UTC submissions;no additional modeled processing delay. Metadata from current capture,not certified historical first-seen or broker custody.',completion_availability_basis='sec_acceptance_exact',completion_sec_accession=acc,completion_sec_accepted_at=stamp,completion_clock_sha256=clock['sha256'],completion_published_at=stamp,completion_available_at=stamp,stock_delivery_model='effective_session_then_native_liquidation',broker_delivery_certified=False)
 validate_stock_merger_cil(event,us_cash_account=True,whole_shares=True);save(HERE/'admitted_event.json',event)
 prep=deepcopy(read(old/'runtime/inputs_repair_v4/prepared.json'));item=prep['markets']['US'];base=read(item['base_config']);before=deepcopy(base)
 events=base['us_corporate_actions'];matches=[i for i,e in enumerate(events) if e['symbol']=='PXD.US'];assert len(matches)==1 and events[matches[0]]['kind']=='unsupported';events[matches[0]]=event
 assert base['us_corporate_actions'][matches[0]]['date']==before['us_corporate_actions'][matches[0]]['date']
 check=deepcopy(base);check['us_corporate_actions'][matches[0]]=before['us_corporate_actions'][matches[0]];assert check==before
 out=HERE/'runtime/inputs_recent';out.mkdir();q=out/'quotes';q.mkdir();bridge=yaml.safe_load(Path(item['bridge']).read_text());links=[]
 for entry in bridge['sources']:
  f=Path(entry['path']);dest=q/f.name;assert sha(f)==item['input_hashes'][str(f)];os.link(f,dest);assert sha(dest)==sha(f)
  links.append(dict(source=str(f),path=str(dest),sha256=sha(dest)));entry['path']=str(dest)
 pxd=pd.read_csv(q/'PXD.US.csv',index_col=0);assert pxd.dropna(subset=['close']).index[-1]=='2024-05-02'
 successor=pd.read_csv(q/'XOM.US.csv',index_col=0);assert '2024-05-03' in successor.index
 for name in ['source_scores.csv','factor_receipts.json','budget_schedule.csv','weekly_calendar.json','market_gate.csv','timing_verification.json']:
  shutil.copyfile(old/'runtime/inputs_recent'/name,out/name)
 (out/'data_bridge.yaml').write_text(yaml.safe_dump(bridge,sort_keys=False));save(out/'base_config.json',base)
 for field in ['bridge','base_config','budget_path']:
  key={'bridge':'bridge_sha256','base_config':'base_config_sha256','budget_path':'budget_sha256'}[field]
  f=out/{'bridge':'data_bridge.yaml','base_config':'base_config.json','budget_path':'budget_schedule.csv'}[field];item[field]=str(f);item[key]=sha(f)
 item['input_hashes']={e['path']:sha(e['path']) for e in bridge['sources']}
 original=read(old/'protocol.json');protocol=deepcopy(original);protocol.update(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),before_new_native_results=True,new_factor_analysis_calls=0,reused_factor_diagnostics=True,primary_question='Complete unchanged weekly portfolio under single sourced PXD merger admission;prior UNKNOWN and factor rejection retained',new_event_requests='Single necessary PXD completion/terms/clock capture',native_extension='Opt-in exact SEC acceptance clock for native stock-merger CIL;default one-hour contract unchanged',old_protocol_sha256=sha(old/'protocol.json'))
 protocol['limitations']+=['PXD completion admitted at exact SEC acceptance13:04:23UTC with no additional delay;current-vintage metadata not certified historical first-seen','PXDwhole delivery and next-session child liquidation remain inherited native research assumptions;unknown fractional proceeds zero and never spendable']
 deps={**original['inputs']}
 for f in [old/'protocol.json',old/'results.json',old/'evidence_manifest.json',HERE/'source_receipts.json',HERE/'terms_receipt.json',HERE/'admitted_event.json',index,filing,HERE/'runtime/reference/sec_submissions.json',Path(terms['path'])]:deps[str(f)]=sha(f)
 protocol['inputs']=deps;save(HERE/'protocol.json',protocol);save(out/'protocol.json',protocol);save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_new_native_accounts=True,financial_parameters_unchanged=True))
 owners=[ROOT/'agent/backtest/engines/stock_merger_cil.py',ROOT/'agent/tests/test_stock_merger_cil.py',ROOT/'agent/tests/test_stock_merger_sec_clock.py',ROOT/'agent/tests/test_clenow_portfolio.py',HERE/'prepare_admission.py',HERE/'signal_engine.py',HERE/'target_audit.py',HERE/'audit_cash.py',HERE/'run_native.py']
 source_hashes={str(f):sha(f) for f in owners};save(HERE/'implementation_freeze.json',dict(source_hashes=source_hashes,before_new_native_accounts=True,financial_rule_changes=False))
 prep.update(protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes={**deps,**source_hashes});save(out/'prepared.json',prep)
 verify=read(old/'screen_summary.json')['input_verification'];save(HERE/'screen_summary.json',dict(calls=0,reused_native_diagnostic_calls=3,diagnostic_results=read(old/'screen_summary.json')['diagnostic_results'],input_verification=verify,prior_factor_rejection_unchanged=True))
 save(HERE/'input_admission_verification.json',dict(single_config_event_changed=True,all_other_config_fields_exact=True,quote_files_exactly_equal=len(links),source_quote_strings_unchanged=True,score_features_budgets_calendars_unchanged=True,sec_index_and_UTC_submissions_clock_agree=True,default_one_hour_rejection_retained=True,stock_delivery_and_fractional_receipt_unverified=True,links=links))
 print('ADMITTED_SINGLE_PXD_EVENT',len(links),'unchanged quote inputs;no new factor diagnostics',flush=True)
if __name__=='__main__':main()
