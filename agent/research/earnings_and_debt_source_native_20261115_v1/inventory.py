"""Source-variable feasibility from cached SEC facts, before scores or labels."""
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict,Counter
import hashlib,json

HERE=Path(__file__).resolve().parent
KEYS=HERE.with_name('operating_indicators_source_native_20261114_v1')/'issuer_cache_keys.json'
def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
def main():
 assert not(HERE/'admission_protocol.json').exists()
 rows=read(KEYS);assert len(rows)==501
 specification={
  'income_before_extraordinary_literal':['IncomeLossBeforeExtraordinaryItems'],
  'continuing_income_candidate_not_assumed_IBQ':['IncomeLossFromContinuingOperations','IncomeLossFromContinuingOperationsIncludingPortionAttributableToNoncontrollingInterest'],
  'gross_long_term_debt_issuance':['ProceedsFromIssuanceOfLongTermDebt'],
  'common_equity_literal':['CommonStockholdersEquity'],
  'excluded_unproved_substitutes':['EarningsPerShareBasic','NetIncomeLoss','StockholdersEquity','CommonStockValue','ProceedsFromIssuanceOfDebt','ProceedsFromDebtNetOfIssuanceCosts']}
 save('admission_protocol.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),
  stage='Before cached SEC tag inventory,source mappings,new factor values or outcome diagnostics',
  source_commit='9f053398c4995651d822e90d81526d0644c6f3e5',
  NumEarnIncrease='Source-positive monthly IBQ differences at12calendar-month lag;3..24month lag boundary branches. Missing differences treated positive by source comparisons;all-positive-through24 boundary yields source default0,not capped8. Do not replace by intuitive count.',
  DebtIssuance='Source-negative grosslongdebtissuance>0 indicator,withcommon-equitylogBM/sharecodefilters;missingdltis maps0 in source code. SEC missing facts are not proof of zero issuance.',
  predeclared_tag_groups=specification,
  no_substitution='No EPS-to-IBQ,netincome-to-continuingincome,total-equity-to-CEQ,net-debt-to-gross-issuance,or-price-based PERMNO guesses without an admitted source contract.',
  dataset_reference='Official OpenSourceAP2026.10 providesstock-levelsignals keyedpermno/month;company ticker identity and observedfull-windowcoverage still require separate proof.',
  issuer_cache_keys=dict(path=str(KEYS),sha256=sha(KEYS)),
  observations='raw tag existence only,not original-report authentication or point-in-time eligibility',
  new_market_or_financial_requests=0,new_dividend_action_requests=0,new_factor_analysis_calls=0,new_accounts=0,goal_complete=False))
 selected={tag for values in specification.values()for tag in values};stats=defaultdict(lambda:dict(issuers=set(),rows=0,units=Counter(),quarter_rows=0,annual_rows=0,labels=set(),descriptions=set()))
 related=defaultdict(set);dependencies={str(KEYS):sha(KEYS)}
 for issuer in rows:
  file=Path(issuer['facts_path']);facts=read(file);assert str(facts['cik']).zfill(10)==issuer['cik']
  dependencies[str(file)]=sha(file);gaap=facts.get('facts',{}).get('us-gaap',{})
  for tag,node in gaap.items():
   if any(word in tag.lower()for word in ['commonstockholder','income','issuanceoflongtermdebt']):related[tag].add(issuer['cik'])
   if tag not in selected:continue
   entry=stats[tag];entry['issuers'].add(issuer['cik']);entry['labels'].add(node.get('label',''));entry['descriptions'].add(node.get('description',''))
   for unit,observations in node.get('units',{}).items():
    entry['units'][unit]+=len(observations);entry['rows']+=len(observations)
    for value in observations:
     if not value.get('start')or not value.get('end'):continue
     try:
      from datetime import date
      days=(date.fromisoformat(value['end'])-date.fromisoformat(value['start'])).days+1
     except ValueError:continue
     entry['quarter_rows']+=75<=days<=105;entry['annual_rows']+=330<=days<=400
 flat={}
 for tag in sorted(selected):
  x=stats[tag];flat[tag]=dict(issuer_records=len(x['issuers']),issuer_ids=sorted(x['issuers']),raw_rows=x['rows'],raw_units=dict(x['units']),raw_quarter_rows=x['quarter_rows'],raw_annual_rows=x['annual_rows'],source_labels=sorted(x['labels']),source_descriptions=sorted(x['descriptions']))
 save('input_dependencies.json',dependencies)
 save('inventory.json',dict(issuer_cache_records=501,raw_facts_sources_rehashed=len(rows),predeclared_tags=flat,related_literal_tag_counts={k:len(v)for k,v in sorted(related.items())},native_input_mapping_admitted=False,new_factors=0,new_factor_analysis_calls=0,new_accounts=0,goal_complete=False))
 print('INVENTORY501',{k:v['issuer_records']for k,v in flat.items()},flush=True)
if __name__=='__main__':main()
