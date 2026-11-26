"""Audit pinned public examples and required inputs;never execute source code."""
from pathlib import Path
from datetime import datetime,timezone
from bs4 import BeautifulSoup
import ast,json,hashlib
HERE=Path(__file__).resolve().parent
LEDGER=HERE.parent/'repurchase_news_2026_native_20261114_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'rules_audit.json').exists();pin=read(HERE/'examples_capture.json');receipts=read(HERE/'reference_receipts.json');assert len(receipts)==6
 for r in receipts:assert r['status']==200 and sha(r['path'])==r['sha256']
 tree=read(HERE/'references/tree.json');assert not tree['truncated'];assert tree['sha']==pin['commit']
 refs=HERE/'references';app=next(p for p in refs.iterdir()if p.name.endswith('98 Example Applications.html'));univ=next(p for p in refs.iterdir()if p.name.endswith('99 Examples.html'))
 blocks=BeautifulSoup(app.read_text(),'html.parser').select('pre.python');assert len(blocks)==3
 classic=blocks[0].get_text();framework=blocks[1].get_text();ast.parse(classic);ast.parse(framework)
 assert 'self._equity = self.add_equity("AAPL", Resolution.DAILY)'in classic and 'self.set_cash(100000)'in classic
 assert 'self._smart_insider_intention_data in data or self._smart_insider_transaction_data in data'in classic
 assert 'self._entry_time = self.time'in classic and 'self._entry_time + timedelta(days=3)'in classic
 assert classic.index('self._entry_time = self.time')<classic.index('self._entry_time + timedelta(days=3)')
 assert 'Insight.price(self.aapl, timedelta(days=3), InsightDirection.UP)'in framework
 soup=BeautifulSoup(univ.read_text(),'html.parser');universe=next(p.get_text()for p in soup.select('pre.python')if 'class SmartInsiderIntentionUniverseAlgorithm'in p.get_text());ast.parse(universe)
 assert 'd.amount_value > 10_000_000'in universe and 'self.date_rules.week_start(spy)'in universe and 'self.time_rules.after_market_open(spy, 1)'in universe and 'PortfolioTarget(symbol, size / buyback_sum)'in universe and 'self.liquidate(removed.symbol)'in universe
 license_text=(refs/'LICENSE').read_text();assert 'Apache License'in license_text and 'Version 2.0'in license_text
 assert sha(LEDGER/'evidence_manifest.json')=='4d561ad61dded1e883a1f62ca602df5663c7550ead9a768b27c3c2cb423731e3'
 for p,h in read(LEDGER/'evidence_manifest.json')['files'].items():assert sha(p)==h,p
 docs=read(LEDGER/'union_documents.json');terms=read(LEDGER/'union_terms.json');assert len(docs)==len(terms)==286
 current=sum(t['authorization_state']=='current_authorization_disclosure'for t in terms);assert current==253
 apple=sum(d['symbol']=='AAPL.US'for d in docs)
 assert all(not({'amount_value','executed_amount','currency','market_cap'}&set(t))for t in terms)
 save('rules_audit.json',dict(status='pinned_rules_and_input_gaps_verified_not_performance',audited_at=datetime.now(timezone.utc).isoformat(),repository=pin['repository'],commit=pin['commit'],repository_license='Apache-2.0',vendor_data_license_or_access_not_granted=True,
  captured_native_HTTP_successes=6,browser_discovery_separate=True,source_code_executed=False,AST_syntax_parses=3,AST_parse_is_not_engine_validation=True,
  manually_read_scope='EntirepinnedCorporateBuybacksExampleApplicationsandtheShareBuybackUniverseExample3section;notentireDocumentationrepository',
  classic=dict(asset='AAPL',source_window=['2024-09-01','2024-12-31'],capital=100000,resolution='daily',trigger='intention OR transaction notification',target_weight=1.0,exit_horizon='3calendar_days_elapsed_then_first_eligible_on_data',new_event_refreshes_clock_before_exit_check=True,not_three_trading_sessions=True,engine_fill_behavior_not_certified=True),
  framework=dict(signal='positivepriceinsight',expiry='3calendar_days',source_code_not_executed=True),
  weekly=dict(selection='weekstart',threshold_amount_value_strictly_greater_than=10000000,currency_normalization_not_inferred=True,weights='amount_value / sum(selectedamount_value)',rebalance='weekstartSPYopen+1minute',liquidate_on_universe_removal=True),
  local_inputs=dict(reviewed_records=286,current_disclosures=253,AAPL_reviewed_records=apple,actual_completed_transactions_certified=0,parsed_vendor_amount_values=0,SmartInsider_feed_rows_captured=0,unknown_original_source_records=368),
  exact_classic_replication_supported=False,exact_weekly_replication_supported=False,insufficient_inputs_not_zero_return=True,
  native_next_gate='Design explicitly labeled SECintentions-onlyadaptation;freeze evidence/version/time/episode/missing policy and exactcalendarhorizon through owningnativeinterfaces;do not substitute monthlyrebalanceor3sessionlabels;Registry/factor_analysisthenSignalEngine/nativefundedaccounts/actualbench',
  original_matched_account_contract_preserved=True,new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_CAGR=None,max_drawdown=None,goal_complete=False))
 print('PINNED_RULES_AUDITED',pin['commit'],'AAPLrecords',apple,'codeexecuted0accounts0')
if __name__=='__main__':main()
