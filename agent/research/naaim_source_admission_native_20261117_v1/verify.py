"""Independent HTMLParser/Decimal public data and feasibility bound check."""
from datetime import datetime,timezone
from decimal import Decimal
from html import unescape
from html.parser import HTMLParser
import csv,json,re
import pandas as pd
from capture import HERE,sha,save


class TableReader(HTMLParser):
 def __init__(self):super().__init__();self.in_cell=False;self.cells=[];self.value=[]
 def handle_starttag(self,tag,attrs):
  if tag=='td':self.in_cell=True;self.value=[]
 def handle_data(self,data):
  if self.in_cell:self.value.append(data)
 def handle_endtag(self,tag):
  if tag=='td' and self.in_cell:self.cells.append(''.join(self.value).strip());self.in_cell=False


def main():
 result=json.loads((HERE/'results.json').read_text());d=json.loads((HERE/'source_diagnostics.json').read_text())
 receipts=json.loads((HERE/'source_receipts.json').read_text())
 assert len(receipts)==6
 for r in receipts:assert sha(r['path'])==r['sha256']
 parser=TableReader();parser.feed((HERE/'references/public_table.html').read_text())
 assert len(parser.cells)==131*8
 with(HERE/'public_table_observations.csv').open() as stream:rows=list(csv.DictReader(stream))
 assert len(rows)==131
 checked=0;dates=[]
 for i,row in enumerate(rows):
  raw=parser.cells[i*8:i*8+8];day=pd.to_datetime(raw[0],format='%m/%d/%Y')
  assert row['survey_date']==str(day.date());dates.append(day)
  for name,value in zip(['NAAIM Number','Bearish','Quarter 1','Quarter 2','Quarter 3','Bullish','Deviation'],raw[1:]):
   assert Decimal(value.replace(',',''))==Decimal(row[name]);checked+=1
 assert min(dates)==pd.Timestamp('2024-02-14') and max(dates)==pd.Timestamp('2026-08-12')
 assert sorted(dates)==list(pd.date_range(min(dates),max(dates),freq='W-WED'))
 raw=(HERE/'references/public_chart.html').read_text();match=re.search(r'data-symfony--ux-chartjs--chart-view-value="([^"]+)"',raw)
 assert match is not None;chart=json.loads(unescape(match[1]))['data'];numbers=next(s['data'] for s in chart['datasets'] if s['label']=='NAAIM Number')
 observed={row['survey_date']:Decimal(row['NAAIM Number']) for row in rows}
 assert len(chart['labels'])==len(numbers)==130
 for day,value in zip(chart['labels'],numbers):assert observed[day]==Decimal(value)
 assert chart['labels'][-1]=='2026-08-05'
 assert d['chart_latest_behind_table_days']==7
 assert d['optimistic_date_only_coverage_upper_bound']==sum(min(dates)<=pd.Timestamp(row['decision']) for row in d['date_bounds'])==31
 assert len(d['unknown_dates_even_under_zero_lag'])==11
 assert result['status']=='source_history_and_availability_not_admitted'
 assert result['actual_admitted_states']==result['actual_accounts']==result['actual_benches']==0
 assert not list(HERE.rglob('*.db')) and not(HERE/'runtime').exists()
 assert result['account_CAGR'] is None and result['account_maximum_drawdown'] is None
 for path,h in d['original14financial_files_exact'].items():assert sha(path)==h,path
 save(HERE/'verification.json',dict(status='verified_public_source_gate_failure',verified_at=datetime.now(timezone.utc).isoformat(),
    table_date_rows_checked=131,table_numeric_cells_checked=checked,chart_table_shared_values_checked=130,
    public_table_original_window_date_bound=31,original_window_missing_even_without_release_delay=11,
    publication_states_not_constructed=True,actual_account_or_SQLite_store_created=False,
    original14financial_files_exact=True,goal_complete=False))
 print('VERIFIED_NAAIM_PUBLIC_SOURCE',131,checked,130,'optimisticbound31of42')

if __name__=='__main__':main()
