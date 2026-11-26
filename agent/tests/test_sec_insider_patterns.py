"""Causal pattern states and conservative unknowns,without financial outcomes."""
from copy import deepcopy
import hashlib,json
import pandas as pd
import pytest
from backtest.loaders import sec_insider_patterns as owner

A='0000000001';B='0000000002';X='0000000010';Y='0000000020'

def event(year,month=3,*,actor=A,issuer=X,filing=None,code='P',valid=True,owners=None):
 date=pd.Timestamp(year=year,month=month,day=10)
 filing=pd.Timestamp(filing) if filing else date+pd.Timedelta(days=1)
 available=(filing+pd.Timedelta(hours=23,minutes=59,seconds=59,milliseconds=999)).tz_localize('America/New_York').tz_convert('UTC')+pd.Timedelta(hours=1)
 return dict(ACCESSION_NUMBER=f'0000000001-{year%100:02d}-{month:06d}',NONDERIV_TRANS_SK=str(month),ISSUERCIK=issuer,SECURITY_TITLE='Common',TRANS_CODE=code,filing_date=filing,available_at=available,owner_ids=owners if owners is not None else (actor,),transaction_date=date,valid_timing_trade=valid,before_history_start=False)

def history(rows,amends=None):
 cols=list(event(2019));ec=pd.DataFrame(rows,columns=cols)
 ec['transaction_date']=pd.to_datetime(ec.transaction_date);ec['available_at']=pd.to_datetime(ec.available_at,utc=True);ec['filing_date']=pd.to_datetime(ec.filing_date)
 ac=pd.DataFrame(amends or [],columns=['ISSUERCIK','owner_ids','filing_date','available_at'])
 ac['available_at']=pd.to_datetime(ac.available_at,utc=True);ac['filing_date']=pd.to_datetime(ac.filing_date)
 return dict(events=ec,amendments=ac,coverage_start=pd.Timestamp('2019-01-01'),coverage_end=pd.Timestamp('2026-09-30'))

def amendment(filing,actor=A,issuer=X):
 r=event(2024,filing=filing,actor=actor,issuer=issuer)
 return {k:r[k] for k in ['ISSUERCIK','owner_ids','filing_date','available_at']}

def states(h):return owner.annual_actor_states(h,years=range(2022,2027))
def get(s,actor,year):return s.set_index(['actor','year']).loc[(actor,year)]
def counts(h,s,date='2024-04-30'):
 return owner.window_buyer_counts(h,s,issuers=[X,Y],decisions=[date])[0].set_index('issuer')

def test_same_month_and_cross_issuer_are_actor_level_with_sales_in_history():
 h=history([event(2019,issuer=X),event(2020,issuer=Y,code='S'),event(2021,issuer=X)])
 s=states(h);assert get(s,A,2022).status=='routine';assert get(s,A,2022).common_months==(3,)
 assert get(s,A,2023).status=='routine' and get(s,A,2023).reason.startswith('carry')


def test_rolling_switch_is_not_main_absorbing_or_trade_month_rule():
 h=history([event(2019),event(2020),event(2021),event(2022,4),event(2023,5)])
 s=states(h);assert get(s,A,2022).status=='routine'
 assert get(s,A,2023).status=='nonroutine' and get(s,A,2024).status=='nonroutine'


def test_missing_year_initial_unknown_not_nonroutine_and_later_carry():
 h=history([event(2019),event(2021,4),event(2022,5)])
 assert get(states(h),A,2022).status=='unknown'
 h=history([event(2019),event(2020,4),event(2021,5),event(2024)])
 s=states(h);assert get(s,A,2022).status=='nonroutine'
 assert get(s,A,2024).status=='nonroutine' and get(s,A,2024).basis_year==2022


def test_annual_public_clock_excludes_late_prior_year_filing():
 h=history([event(2019),event(2020,4),event(2021,5,filing='2022-01-03')])
 assert get(states(h),A,2022).status=='unknown'
 h=history([event(2019),event(2020,4),event(2021,5,filing='2021-12-31')])
 # EOD plus1h falls after the annual freeze;filing date alone cannot admit it.
 assert get(states(h),A,2022).status=='unknown'


def test_joint_and_invalid_history_taint_only_when_known():
 h=history([event(2019),event(2020,4),event(2021,5),event(2024,valid=False,owners=(A,B))])
 s=states(h);assert get(s,A,2024).status=='nonroutine'
 assert get(s,A,2025).status=='unknown' and get(s,B,2025).status=='unknown'


def test_midyear_amendment_does_not_rewrite_annual_state_but_blocks_current_purchase():
 rows=[event(2019),event(2020,4),event(2021,5),event(2024,2)]
 h=history(rows,[amendment('2024-04-05')]);s=states(h)
 assert get(s,A,2024).status=='nonroutine'
 assert get(s,A,2025).status=='unknown'
 c=counts(h,s);assert pd.isna(c.at[X,'nonroutine_buyers'])
 assert 'unresolved_actor' in c.at[X,'uncertainty'] and 'issuer_amendment' in c.at[X,'uncertainty']


def test_amendment_during_lag_blocks_prior_month_window_even_when_no_buyers():
 h=history([event(2019),event(2020,4),event(2021,5)],[amendment('2024-04-29')]);s=states(h)
 c=counts(h,s);assert pd.isna(c.at[X,'nonroutine_buyers']) and c.at[Y,'nonroutine_buyers']==0


def test_transaction_year_state_not_later_filing_or_decision_year():
 # 2021trade reported in Feb2024cannot borrow a2024classification.
 h=history([event(2019),event(2020,4),event(2021,5),event(2021,7,filing='2024-02-15')]);s=states(h)
 assert get(s,A,2024).status=='nonroutine'
 c=counts(h,s);assert pd.isna(c.at[X,'nonroutine_buyers']) and 'unclassified' in c.at[X,'uncertainty']


def test_unique_buyers_not_transaction_count_with_common_known_mask():
 rows=[event(2019),event(2020,4),event(2021,5),event(2024,1),event(2024,2)]
 rows += [event(y,actor=B) for y in [2019,2020,2021]]+[event(2024,2,actor=B)]
 h=history(rows);c=counts(h,states(h));assert c.at[X,'classified_buyers']==2 and c.at[X,'nonroutine_buyers']==1
 assert c.at[Y,'classified_buyers']==c.at[Y,'nonroutine_buyers']==0


def test_future_mutation_and_truncation_leave_earlier_states_and_counts_exact():
 rows=[event(2019),event(2020,4),event(2021,5),event(2024,2),event(2025,8,valid=False)]
 full=history(rows,[amendment('2025-09-01')]);past=history(rows[:-1]);a=states(full);b=states(past)
 pd.testing.assert_frame_equal(a[a.year.le(2024)].reset_index(drop=True),b[b.year.le(2024)].reset_index(drop=True),check_exact=True)
 pd.testing.assert_frame_equal(counts(full,a),counts(past,b),check_exact=True)


def test_unknown_owner_amendment_cross_issuer_association_has_public_clock():
 am=amendment('2024-06-01');am['owner_ids']=()
 h=history([event(2019),event(2020,4),event(2021,5),event(2024,2,issuer=Y),event(2024,5,issuer=Y)], [am]);s=states(h)
 assert counts(h,s).at[Y,'nonroutine_buyers']==1
 assert pd.isna(counts(h,s,'2024-07-31').at[Y,'nonroutine_buyers'])


def test_source_coverage_and_state_clocks_reject_instead_of_zero():
 h=history([event(2019),event(2020,4),event(2021,5)]);s=states(h)
 with pytest.raises(ValueError,match='coverage'):counts(h,s,'2026-10-30')
 s.loc[s.year.eq(2024),'available_at']+=pd.Timedelta(days=1)
 with pytest.raises(ValueError,match='January1'):counts(h,s)
 with pytest.raises(ValueError,match='three complete'):owner.annual_actor_states(h,years=[2021])


def test_native_original_archive_receipts_keys_P_and_S_but_no_amount(tmp_path):
 # Exercise the existing native archive parser and the new input owner together.
 from pathlib import Path
 import importlib.util
 spec=importlib.util.spec_from_file_location('archive_fixture',Path(__file__).with_name('test_sec_insider.py'))
 fixture=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixture);archive=fixture.archive
 def change(rows):
  rows['SUBMISSION.tsv'][0].update(FILING_DATE='03-JAN-2019')
  rows['NONDERIV_TRANS.tsv'][0].update(TRANS_CODE='S',TRANS_ACQUIRED_DISP_CD='D',TRANS_DATE='02-JAN-2019',TRANS_PRICEPERSHARE='')
 p=tmp_path/'2019q1_form345.zip';payload=archive(change);p.write_bytes(payload)
 receipt=dict(status='CAPTURED',http_status=200,sha256=hashlib.sha256(payload).hexdigest(),url='https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/2019q1_form345.zip')
 p.with_suffix('.zip.receipt.json').write_text(json.dumps(receipt))
 h=owner.admitted_pattern_history([p],expected_quarters=['2019q1']);assert h['events'].TRANS_CODE.tolist()==['S'] and h['events'].valid_timing_trade.all()
 assert not any('price' in c.lower() or 'value' in c.lower() for c in h['events'])
 with pytest.raises(ValueError,match='Missing/unexpected'):owner.admitted_pattern_history([p],expected_quarters=['2019q1','2019q2'])
 with pytest.raises(ValueError,match='Duplicate archive'):owner.admitted_pattern_history([p,p],expected_quarters=['2019q1'])
 receipt['sha256']='bad';p.with_suffix('.zip.receipt.json').write_text(json.dumps(receipt))
 with pytest.raises(ValueError,match='receipt/hash'):owner.admitted_pattern_history([p],expected_quarters=['2019q1'])
