"""Public-source feasibility diagnostics only; no stock signals or returns."""
from datetime import datetime,timezone
from decimal import Decimal
import json,re
import pandas as pd
from bs4 import BeautifulSoup
from capture import HERE,ROOT,sha,save


def read(p):return json.loads(p.read_text())


def main():
 assert not(HERE/'results.json').exists()
 p=read(HERE/'protocol.json');receipts=read(HERE/'source_receipts.json');byname={r['name']:r for r in receipts}
 for r in receipts:assert sha(r['path'])==r['sha256']
 for path,h in p['owners'].items():assert sha(path)==h,path
 assert len(receipts)==6 and all(r['complete'] for r in receipts)
 assert all(byname[n]['status']==200 for n in ['official_index','official_faq','public_number','public_chart','public_table'])
 assert byname['source_newsletter_2018']['status']==404
 html=BeautifulSoup((HERE/'references/public_table.html').read_bytes(),'html.parser')
 table=html.find('table');assert table is not None
 headers=[n.get_text(' ',strip=True) for n in table.select('thead th')]
 expected=['Date','NAAIM Number','Bearish','Quarter 1','Quarter 2','Quarter 3','Bullish','Deviation']
 assert headers==expected,headers
 rows=[]
 for tr in table.select('tbody tr'):
  cells=[n.get_text(' ',strip=True) for n in tr.find_all('td')]
  assert len(cells)==8
  day=pd.to_datetime(cells[0],format='%m/%d/%Y');values=[Decimal(v.replace(',','')) for v in cells[1:]]
  assert all(v.is_finite() for v in values)
  average,bear,q1,median,q3,bull,sd=values
  assert Decimal(-200)<=bear<=q1<=median<=q3<=bull<=Decimal(200)
  assert bear<=average<=bull and sd>=0
  rows.append(dict(survey_date=str(day.date()),**dict(zip(headers[1:],cells[1:]))))
 data=pd.DataFrame(rows);dates=pd.DatetimeIndex(data.survey_date)
 assert len(dates)==len(dates.unique()) and dates.is_monotonic_decreasing
 assert dates.sort_values().equals(pd.date_range(dates.min(),dates.max(),freq='W-WED'))
 data.to_csv(HERE/'public_table_observations.csv',index=False)
 # Source chart includes its displayed bootstrap data, not a private API.
 chart=BeautifulSoup((HERE/'references/public_chart.html').read_bytes(),'html.parser')
 node=chart.select_one('canvas[data-symfony--ux-chartjs--chart-view-value]');assert node is not None
 payload=json.loads(node['data-symfony--ux-chartjs--chart-view-value'])
 selected=next(s for s in payload['data']['datasets'] if s['label']=='NAAIM Number')
 labels=payload['data']['labels'];assert len(labels)==len(selected['data'])
 bydate=data.set_index('survey_date')['NAAIM Number'].to_dict()
 for d,v in zip(labels,selected['data']):assert Decimal(v)==Decimal(bydate[d])
 # No strategy inferred from chart's incidental S&P500 display series.
 original=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
 for path,h in original.items():assert sha(path)==h,path
 meta=read(HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/metadata.json')
 decisions=pd.DatetimeIndex(meta['evaluations']);assert len(decisions)==42
 # Even zero-publication-lag and unlimited staleness cannot supply prehistory.
 # This is an optimistic coverage upper bound, not admitted trading states.
 bound=[]
 for day in decisions:
  known=dates[dates<=day]
  bound.append(dict(decision=str(day.date()),date_only_upper_bound_known=bool(len(known)),
    last_survey_under_unusable_zero_lag_assumption=str(known.max().date()) if len(known) else None))
 upper=sum(r['date_only_upper_bound_known'] for r in bound)
 assert upper<p['minimum_known_decisions']
 index_text=BeautifulSoup((HERE/'references/official_index.html').read_bytes(),'html.parser').get_text(' ',strip=True)
 faq_text=BeautifulSoup((HERE/'references/official_faq.html').read_bytes(),'html.parser').get_text(' ',strip=True)
 assert 'three-month delay' in index_text
 assert 'more than 20 years' in faq_text and 'Beginning August 1' in faq_text
 # The FAQ's year is not explicit: do not infer an effective2026date for a
 # historical availability regime just from a current copyright year.
 number=BeautifulSoup((HERE/'references/public_number.html').read_bytes(),'html.parser').get_text(' ',strip=True)
 save(HERE/'source_diagnostics.json',dict(survey_rows=len(data),numeric_table_cells=7*len(data),
   earliest_survey=str(dates.min().date()),latest_table_survey=str(dates.max().date()),
   weekly_Wednesday_grid_complete=True,chart_rows=len(labels),latest_chart_survey=labels[-1],
   chart_table_shared_numeric_cells_exact=len(labels),chart_latest_behind_table_days=int((dates.max()-pd.Timestamp(labels[-1])).days),
   public_number_text=number,source_metadata_does_not_supply_historical_publication_timestamps=True,
   current_public_delay_months=3,subscription_effective_year_from_official_FAQ=None,
   required_decisions=42,optimistic_date_only_coverage_upper_bound=upper,required_known=p['minimum_known_decisions'],
   unknown_dates_even_under_zero_lag=[r['decision'] for r in bound if not r['date_only_upper_bound_known']],
   date_bounds=bound,original14financial_files_exact=original,
   source_chart_incidental_SP500_prices_not_used_for_returns=True,actual_native_macro_states=0))
 documents=read(HERE/'native_document_readback.json')
 calls=sum(len(d.get('parts',[])) for d in documents)
 result=dict(status='source_history_and_availability_not_admitted',
   observed_public_survey_rows=len(data),source_script_GETs=6,source_script_200s=5,source_script_404s=1,
   native_DocReader_calls=calls,optimistic_known_month_upper_bound=upper,minimum_required=p['minimum_known_decisions'],
   actual_admitted_states=0,new_Registry_factors=0,actual_factor_analysis_calls=0,actual_sdm_artifacts=0,
   actual_hypotheses=0,actual_accounts=0,actual_benches=0,account_CAGR=None,account_maximum_drawdown=None,
   rejection_reasons=['Publictable/chart begin2024Feb,missing original2023decisionprehistory;zero-lag upperboundbelow36',
      'SurveyWednesday is not a publication timestamp;current3monthdelay has no certified historical effectiveyear/version clock',
      'Pinned2018newsletter originalURL404;do not reconstruct its trading rules from search snippets'],
   no_signin_purchase_or_restricted_endpoint_attempt=True,no_equity_account_return_claim=True,
   goal_complete=False,independent_OOS=False)
 save(HERE/'results.json',result)
 print('NAAIM_SOURCE_NOT_ADMITTED',result,flush=True)

if __name__=='__main__':main()
