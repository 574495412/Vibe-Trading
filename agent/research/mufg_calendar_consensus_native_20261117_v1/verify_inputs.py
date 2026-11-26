"""Independent lxml/Decimal source, clock and state review; no native calls."""
from collections import Counter
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo
import json,re
from urllib.parse import urlsplit

import exchange_calendars as xcals
from lxml import html
import pandas as pd
from freeze_and_capture import HERE,read,save,sha

def text(node):return ' '.join(node.text_content().split())

def main():
 result=read(HERE/'input_results.json');assert result['status']=='native_input_support_rejected'
 out=HERE/'runtime_v2';forecasts=pd.read_csv(out/'forecast_contract.csv',dtype=str).set_index('release_id')
 pairs=pd.read_csv(out/'known_surprises.csv',dtype=str).set_index('release_id')
 captures=read(HERE/'document_capture_v2.json')['captures'];proof=[];unknown_evidence=[]
 unknown={r['reference_period']:r for r in read(out/'source_unknowns.json')}
 bls={r['url']:r for r in read(HERE.parent/'bls_macro_state_repair_native_20261112_v1/capture_progress.json')['receipts']if r.get('status')==200}
 dependencies={};max_error=Decimal(0)
 for item in captures:
  receipt=item['receipt'];path=Path(receipt['path']);assert sha(path)==receipt['sha256']
  dependencies[str(path)]=receipt['sha256'];tree=html.fromstring(path.read_bytes())
  assert tree.xpath('//h1')[0].text_content().strip()=='FX Weekly'
  tables=[]
  for table in tree.xpath('//table'):
   rows=[[text(c)for c in row.xpath('./th|./td')]for row in table.xpath('.//tr')]
   if rows and len(rows[0])==8 and rows[0][0:2]==['Ccy','Date']and rows[0][5]=='Consensus':tables.append((table,rows))
  assert len(tables)==1
  table,rows=tables[0];period=item['reference_period'];identity='CPI_YOY:'+period
  match=re.search(r'fx-weekly-(\d{1,2}-[a-z]+-\d{4})/',item['source_url'])
  pub=datetime.strptime(match[1],'%d-%B-%Y').date()
  byline=tree.xpath('//*[contains(concat(" ",normalize-space(@class)," ")," publication-header__details ")]')[0]
  visible=[text(c)for c in byline.xpath('.//li')if ','in text(c)and re.search(r'\d{4}$',text(c))]
  assert len(visible)==1 and pd.Timestamp(visible[0]).date()==pub
  headline=[row for row in rows[1:]if len(row)==8 and row[0]=='USD'and re.sub(r'\s+','',row[3]).casefold()in {'cpiyoy','cpi(yoy)'}]
  if identity not in forecasts.index:
   reason=unknown[period];detail=reason.get('reason',reason['status'])
   if detail=='Source calendar GMT/BST disagrees with London season':
    assert headline and rows[0][2]=='BST'
    assert all(pd.Timestamp(item['release_at']).tz_convert('Europe/London').utcoffset()==timedelta(0)for _ in headline)
   elif detail=='Complete explicit weekly row widths required':assert any(len(row)!=8 for row in rows[1:])
   elif detail=='Unambiguous complete weekly calendar date orientation required':
    admissible=[]
    for fmt in ['%m/%d/%Y','%d/%m/%Y']:
     try:days=[datetime.strptime(r[1],fmt).date()for r in rows[1:]]
     except ValueError:continue
     if all(pub<=d<=pub+timedelta(days=12)for d in days):admissible.append(days)
    assert not admissible or any(d!=admissible[0]for d in admissible[1:])
   elif detail=='Explicit adjacent original calendar source caption required':
    following=table.xpath('following::p[not(ancestor::table)][1]')
    assert not following or not text(following[0]).lower().startswith('source:')
   else:
    assert reason['status']=='unknown_missing_or_duplicate_matching_headline_calendar_row'
    assert not headline
   unknown_evidence.append(dict(reference_period=period,reason=detail,headline_row_present=bool(headline)))
   continue
  assert len(headline)==1;row=headline[0];f=forecasts.loc[identity];pair=pairs.loc[identity]
  value=Decimal(row[5].rstrip('%'));assert row[5].endswith('%')and value==Decimal(f.value)
  assert row[4].casefold()in {pd.Period(period).strftime('%b').casefold(),pd.Period(period).strftime('%B').casefold()}
  # Choose calendar orientation independently from target known release date.
  valid=[]
  for fmt in ['%m/%d/%Y','%d/%m/%Y']:
   try:dates=[datetime.strptime(r[1],fmt).date()for r in rows[1:]]
   except ValueError:continue
   if all(pub<=d<=pub+timedelta(days=12)for d in dates):valid.append(dates)
  assert valid and all(d==valid[0]for d in valid)
  day=valid[0][rows[1:].index(row)];h,m=map(int,row[2].split(':'))
  offset=timedelta(hours=rows[0][2]=='BST')
  clock=datetime.combine(day,datetime.min.time(),tzinfo=timezone(offset))+timedelta(hours=h,minutes=m)
  assert clock==datetime.fromisoformat(item['release_at'])
  assert clock.astimezone(ZoneInfo('Europe/London')).utcoffset()==offset
  bound=datetime.combine(pub+timedelta(days=1),datetime.min.time(),tzinfo=ZoneInfo('Europe/London')).astimezone(timezone.utc)
  assert not tree.xpath('//meta[@property="article:modified_time"or@name="dateModified"]')
  assert datetime.fromisoformat(f.published_at)==bound and datetime.fromisoformat(f.available_at)==bound+timedelta(hours=1)
  assert bound+timedelta(hours=1)<clock
  assert f.forecast_source_id=='MUFG_weekly_calendar'and f.forecast_statistic=='consensus_unspecified'
  assert f.content_sha256==receipt['sha256']and f.source_url==item['source_url']
  assert f.unit=='percent'and f.transformation=='YoY'and f.seasonal_adjustment=='NSA'
  receipt_bls=bls[pair.actual_source_url];assert sha(receipt_bls['path'])==pair.actual_content_sha256
  dependencies[receipt_bls['path']]=pair.actual_content_sha256
  tableA=re.split(r'(?m)^(?:\|\s*)?Footnotes\b',Path(receipt_bls['path']).read_text().split('Table A.',1)[1],maxsplit=1)[0]
  markdown=[line for line in tableA.splitlines()if line.startswith('| All items |')]
  if markdown:
   assert len(markdown)==1;cells=markdown[0].strip('| ').split('|')[1:]
  else:
   found=re.findall(r'(?m)^All items\n\s*\n([ \t0-9.\-+]+)',tableA);assert len(found)==1;cells=found[0].split()
  assert len(cells)==8;actual=Decimal(cells[-1].strip());assert actual==Decimal(pair.actual_value)
  error=abs(actual-value-Decimal(pair.surprise));assert error<Decimal('1e-15');max_error=max(max_error,error)
  proof.append(dict(release_id=identity,source_forecast=float(value),original_actual=float(actual),difference=float(actual-value)))
 assert len(proof)==len(forecasts)==len(pairs)==7 and len(unknown_evidence)==22
 actuals=pd.read_csv(HERE.parent/'macro_surprise_admission_native_20261112_v1/runtime/initial_release_contract.csv')
 actuals=actuals[actuals.series_id.eq('CPI_YOY')&actuals.release_stage.eq('initial')]
 states=pd.read_csv(out/'headline_surprise_states.csv');cal=xcals.get_calendar('XNYS',start='2023-03-01',end='2026-09-01')
 original_clocks=read(HERE.parent/'financial_factor_expansion_20261105_v1/formation/decisions.json')
 counts=Counter();decisions=[]
 for s in states.itertuples(index=False):
  cutoff=cal.session_close(pd.Timestamp(s.decision));assert cutoff==pd.Timestamp(s.decision_at)
  old=pd.Timestamp(original_clocks[s.decision]['asof']);assert old==cutoff+pd.Timedelta(minutes=5)
  for frame in [actuals,forecasts]:
   clocks=pd.to_datetime(frame.available_at,utc=True)
   assert not((clocks>cutoff)&(clocks<=old)).any()
  visible=actuals[(pd.to_datetime(actuals.published_at,utc=True)<=cutoff)&(pd.to_datetime(actuals.available_at,utc=True)<=cutoff)]
  latest=visible.sort_values(['reference_period','published_at']).iloc[-1]
  assert latest.release_id==s.release_id and latest.reference_period==s.reference_period
  expected=str(pd.Period(s.decision,freq='M')-1);assert expected==s.expected_reference_period
  known=False;high=None
  if latest.reference_period!=expected:status='unknown_expected_monthly_reference'
  elif latest.release_id not in forecasts.index:status='unknown_no_pre_release_forecast'
  else:
   f=forecasts.loc[latest.release_id]
   assert pd.Timestamp(f.available_at)<pd.Timestamp(latest.published_at)
   difference=Decimal(str(latest.value))-Decimal(f.value);known=True;high=difference>0;status='known'
   assert abs(float(difference)-s.surprise)<1e-15
  assert bool(s.state_known)==known and s.status==status
  if known:
   assert str(s.risk_high).lower()==str(high).lower();counts['known_decisions']+=1;counts['hot'if high else'cool']+=1
  else:assert pd.isna(s.risk_high);counts['unknown_decisions']+=1
  decisions.append(dict(decision=s.decision,status=status,known=known,high=high,close=str(cutoff),original_closeplus5=str(old)))
 for key in ['known_decisions','hot','cool','unknown_decisions']:assert counts[key]==result[key]
 baseline=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
 assert len(baseline)==14
 for path,digest in baseline.items():assert sha(path)==digest,path
 assert not result['input_gate_passed']and result['new_native_accounts']==result['new_actual_benches']==0
 assert result['calendar_cagr']is None and result['max_drawdown']is None
 assert not list(HERE.rglob('strategy_store*.db'))
 original_manifest=read(HERE.parent/'factset_cpi_window_native_20261116_v2/evidence_manifest.json')['files']
 old_macro=HERE/'prior_owner_sources/macro_surprises.py'
 original_owner=HERE.parents[2]/'agent/backtest/loaders/macro_surprises.py'
 assert sha(old_macro)==original_manifest[str(original_owner)]
 save(HERE/'independent_verification.json',dict(at=datetime.now(timezone.utc).isoformat(),
  source_forecast_and_BLS_rows=len(proof),independent_unknown_source_reasons=len(unknown_evidence),
  independent_decisions=42,known_decisions=counts['known_decisions'],hot=counts['hot'],cool=counts['cool'],unknown=counts['unknown_decisions'],
  max_decimal_surprise_error=float(max_error),source_rows=proof,unsupported_sources=unknown_evidence,
  source_dependencies=dependencies,decisions=decisions,original14financial_files_exact=baseline,
  original_closeplus5_same_information_sets=True,native_functions_called=0,
  prior_FactSet_macro_owner_exact_archive_sha256=sha(old_macro),new_accounts=0,new_benches=0,goal_complete=False))
 print('INDEPENDENT_INPUTS_VERIFIED',len(proof),len(unknown_evidence),dict(counts),flush=True)

if __name__=='__main__':main()
