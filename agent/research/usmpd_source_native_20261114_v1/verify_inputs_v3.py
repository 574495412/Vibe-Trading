"""Native input calls with independent raw XML/cell and clock reconciliation."""
from datetime import datetime, timezone
from pathlib import Path
from io import BytesIO
from collections import Counter
from zoneinfo import ZoneInfo
import hashlib
import json
import re
import zipfile
import xml.etree.ElementTree as ET
import numpy as np
import pandas as pd

from backtest.loaders.usmpd import load_usmpd_workbook, usmpd_observations_at, KINDS, RATES, RETURNS
from src.tools.doc_reader_tool import DocReaderTool

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n')

def main():
    assert not (HERE/'results.json').exists()
    checks=ET.parse(HERE/'required_checks_v3.xml').getroot()
    counts={k:sum(int(s.get(k,0))for s in checks.iter('testsuite'))for k in ['tests','failures','errors','skipped']}
    assert counts['tests']==40 and not any(counts[k]for k in ['failures','errors','skipped']),counts
    receipts=read(HERE/'source_receipts.json');record=next(r for r in receipts if r['path'].endswith('USMPD.xlsx'))
    for r in receipts:assert sha(r['path'])==r['sha256'] and r['status']==200
    paths=[ROOT/p for p in ['agent/backtest/loaders/usmpd.py','agent/tests/test_usmpd.py','agent/backtest/loaders/historical_events.py','agent/src/tools/doc_reader_tool.py']]+[Path(__file__).resolve()]
    owners={str(p):sha(p)for p in paths}
    save('implementation_freeze_v3.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_new_native_input_computation=True,owner_hashes=owners,source_hashes={r['path']:r['sha256']for r in receipts},JUnit=counts))
    native=load_usmpd_workbook(record['path'],expected_sha256=record['sha256'],captured_at=record['captured_at'])
    native.to_parquet(HERE/'runtime/usmpd_observations.parquet',index=False)

    # Independent XML, no pandas/openpyxl source parsing and no native helpers.
    ns={'x':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    parsed={}; raw_sheet_counts={}; readme=[]
    with zipfile.ZipFile(record['path']) as archive:
        for number,kind in enumerate(['README',*KINDS],1):
            rows=[]
            for row in ET.fromstring(archive.read(f'xl/worksheets/sheet{number}.xml')).findall('x:sheetData/x:row',ns):
                values={}
                for c in row.findall('x:c',ns):
                    col=re.match('[A-Z]+',c.attrib['r'])[0]; t=c.attrib.get('t');v=c.find('x:v',ns)
                    if t=='inlineStr':value=''.join(c.itertext())
                    elif v is None:value=None
                    elif t=='n' or t is None:value=float(v.text)
                    else:raise AssertionError(('Unexpected exact source cell type',c.attrib))
                    values[col]=value
                rows.append(values)
            if kind=='README':readme=rows;continue
            columns=rows[0];data=[]
            for row in rows[1:]:
                item={name:row.get(col)for col,name in columns.items()}
                # Excel serials are source numbers; sub-ms uncertainty is not a
                # historical dissemination clock. Native timestamps are millisecond-rounded.
                for col in ['Date','date_time']:
                    item[col]=(pd.Timestamp('1899-12-30')+pd.Timedelta(days=item[col])).round('ms')
                data.append(item)
            parsed[kind]=data;raw_sheet_counts[kind]=len(data)
    indexed={(r.event_kind,r.event_at,r.instrument):r for r in native.itertuples(index=False)}
    pcs={x['Date']:x for x in parsed['Press Conferences']}
    cells=0;clock_events=0
    for kind,data in parsed.items():
        for item in data:
            event=item['date_time'].tz_localize(ZoneInfo('America/New_York')).tz_convert('UTC')
            end=event+pd.Timedelta(minutes=60 if kind=='Press Conferences' else 20)
            if kind=='Monetary Events' and item['PC']==1:
                end=pcs[item['Date']]['date_time'].tz_localize(ZoneInfo('America/New_York')).tz_convert('UTC')+pd.Timedelta(minutes=60)
            for field in (*RATES,*RETURNS):
                actual=indexed[(kind,event,field)];expected=item[field]
                if expected is None:assert not actual.value_known and pd.isna(actual.value)
                else:assert actual.value_known and actual.value==expected
                assert actual.unit==('percentage_points'if field in RATES else 'percent_return')
                assert actual.window_start_at==event-pd.Timedelta(minutes=10)
                assert actual.window_end_at==end
                assert actual.modeled_available_at==end+pd.Timedelta(hours=1)
                assert actual.captured_available_at==max(pd.Timestamp(record['captured_at']),end+pd.Timedelta(hours=1))
                cells+=1
            clock_events+=1
    assert len(indexed)==cells==len(native)
    # Boundary/prefix queries of the actual native public input interface.
    comparisons=0
    events=native.drop_duplicates('event_id')
    for row in events.itertuples(index=False):
        for instant in [row.modeled_available_at-pd.Timedelta(nanoseconds=1),row.modeled_available_at]:
            got=usmpd_observations_at(native,as_of=instant,counterfactual_event_clock=True)
            expected=native[native.modeled_available_at.le(instant)]
            assert list(zip(got.event_id,got.instrument))==list(zip(expected.event_id,expected.instrument))
            assert got.window_end_at.le(instant).all()
            comparisons+=1
    prefixes=[]
    for cutoff in ['2023-06-30T20:00:00Z','2024-12-31T21:00:00Z','2026-09-30T20:00:00Z']:
        before=usmpd_observations_at(native,as_of=cutoff,counterfactual_event_clock=True)
        future=native.modeled_available_at.gt(pd.Timestamp(cutoff))
        assert future.any()
        mutated=native.copy();mutated.loc[future & mutated.value_known,'value']=-987654.
        pd.testing.assert_frame_equal(before,usmpd_observations_at(mutated,as_of=cutoff,counterfactual_event_clock=True),check_exact=True)
        pd.testing.assert_frame_equal(before,usmpd_observations_at(native[~future],as_of=cutoff,counterfactual_event_clock=True),check_exact=True)
        assert usmpd_observations_at(native,as_of=cutoff).empty
        prefixes.append(dict(as_of=cutoff,observed_rows=len(before),actual_future_rows_mutated=int(future.sum()),default_capture_rows=0))
    # Full native source-method ingestion; source R is read, never executed.
    derived=HERE/'runtime/reference/README_derived.txt'
    derived.write_text('Exact workbook README cells; original SHA256 '+record['sha256']+'\n'+'\n'.join(str(v)for r in readme for v in r.values()if v is not None)+'\n')
    doc_receipts=[]
    for p in [derived,*[(HERE/'runtime/reference/surprise_archive'/n)for n in ['README.md','mps.R','gss.R']]]:
        result=json.loads(DocReaderTool().execute(file_path=str(p)))
        assert result['status']=='ok' and not result['truncated']
        doc_receipts.append(dict(path=str(p),sha256=sha(p),result=result))
    save('native_method_reading.json',doc_receipts)
    within=native[native.event_at.between(pd.Timestamp('2023-04-03T00:00:00Z'),pd.Timestamp('2026-09-30T23:59:59Z'))]
    result=dict(status='verified_conditional_raw_input_only',source_SHA256=record['sha256'],source_vintage='2026-10-30',
        source_event_counts=raw_sheet_counts,total_source_event_windows=clock_events,raw_instrument_cells=cells,
        finite_cells=int(native.value_known.sum()),unknown_cells=int((~native.value_known).sum()),
        full_account_window_event_counts=within.drop_duplicates('event_id').event_kind.value_counts().to_dict(),
        full_account_window_cells=len(within),full_account_window_unknown_cells=int((~within.value_known).sum()),
        independent_raw_value_max_error=0.,actual_native_boundary_calls=comparisons,prefix_checks=prefixes,
        default_actual_capture_historical_rows=0,current_full_sample_PCA_rejected_for_historical_signals=True,
        statement_press_combined_overlaps_not_independent=True,historical_first_seen_certified=False,
        prior_vintage_revision_continuity_certified=False,complete_media_news_coverage=False,
        new_Registry_factors=0,new_factor_analysis_calls=0,new_funded_accounts=0,new_benches=0,
        calendar_CAGR=None,max_drawdown=None,goal_complete=False,source_requests=3,stock_OHLC_requests=0,
        dividend_requests=0,corporate_action_requests=0,orders=0,services_changed=False,
        next_gate='Freeze a trading hypothesis only after selecting raw instrument and causal estimation contract; any account remains conditional on vintage availability and actual native execution')
    for p,h in owners.items():assert sha(p)==h,p
    for r in receipts:assert sha(r['path'])==r['sha256']
    save('results.json',result);print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()
