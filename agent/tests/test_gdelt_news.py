import io,zipfile
import pandas as pd
import pytest
from backtest.loaders.gdelt_news import GKG_FIELDS,parse_gkg_zip,expected_gkg_batches,complete_gkg_coverage,match_dated_organizations
STAMP=pd.Timestamp('2023-03-31T19:00:00Z')
URL='https://data.gdeltproject.org/gdeltv2/20230331190000.gkg.csv.zip'

def archive(**kwargs):
    row={k:'' for k in GKG_FIELDS};row.update(record_id='20230331190000-1',date='20230331190000',source_collection='1',source_common_name='example.com',document_url='https://example.com/news',persons='Jane Smith',organizations='ACME HOLDINGS INC',enhanced_organizations='ACME HOLDINGS INC,25',tone='-2,1,3,4,5,6,100');row.update(kwargs)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:z.writestr('batch.csv','\t'.join(row[k] for k in GKG_FIELDS)+'\n')
    return out.getvalue()

def records():return parse_gkg_zip(archive(),STAMP,source_url=URL)

def aliases(**kwargs):
    row=dict(alias='Acme Holdings Inc.',symbol='ACME.US',cik='0000000001',valid_from='2022-01-01T00:00:00Z',valid_to='2024-01-01T00:00:00Z',known_at='2022-01-01T00:00:00Z',source_url='https://example.com/filing',source_sha256='a'*64);row.update(kwargs)
    return pd.DataFrame([row])

def test_named_field_mapping_clock_and_provenance():
    r=records().iloc[0];assert r.organizations=='ACME HOLDINGS INC' and r.enhanced_organizations=='ACME HOLDINGS INC,25' and r.document_tone==-2
    assert r.available_at==STAMP+pd.Timedelta(hours=1) and len(r.archive_sha256)==len(r.record_sha256)==64

@pytest.mark.parametrize('kwargs',[dict(date='20230331191500'),dict(tone='nan,1,3,4,5,6,100'),dict(source_collection='2'),dict(document_url='file://secret'),dict(record_id='20230331190000-wrong')])
def test_malformed_batch_rejects(kwargs):
    with pytest.raises(ValueError):parse_gkg_zip(archive(**kwargs),STAMP,source_url=URL)

def test_exact_source_url_and_naive_clock_reject():
    with pytest.raises(ValueError):parse_gkg_zip(archive(),STAMP,source_url=URL+'?latest=1')
    with pytest.raises(ValueError):parse_gkg_zip(archive(),STAMP.tz_localize(None),source_url=URL)

def test_full_day_expected_buckets_and_one_gap_is_unknown():
    start=STAMP-pd.Timedelta(hours=23);end=STAMP+pd.Timedelta(hours=1);expected=expected_gkg_batches(start,end)
    assert len(expected)==96 and expected[-1]==STAMP and expected[0]+pd.Timedelta(hours=1)-pd.Timedelta(minutes=15)==start
    receipts=pd.DataFrame(dict(batch_at=expected,http_status=200,parse_status='ok',rows=1,archive_sha256='a'*64))
    assert complete_gkg_coverage(receipts,start,end)['coverage_complete']
    receipts.loc[23,'http_status']=404
    result=complete_gkg_coverage(receipts,start,end);assert not result['coverage_complete'] and result['accepted_batches']==95 and len(result['missing_batches'])==1
    receipts.loc[23,'http_status']=200;receipts.loc[23,'parse_status']='error'
    assert not complete_gkg_coverage(receipts,start,end)['coverage_complete']

def test_early_close_grid_ends_at_actual_cutoff():
    import exchange_calendars as xcals
    cutoff=xcals.get_calendar('XNYS').session_close('2024-07-03');batch=expected_gkg_batches(cutoff-pd.Timedelta(days=1),cutoff)
    assert batch[-1]==pd.Timestamp('2024-07-03T16:00:00Z') and len(batch)==96

def test_exact_historical_name_candidate_without_sentiment():
    match=match_dated_organizations(records(),aliases())['mentions'];assert len(match)==1 and match.iloc[0].symbol=='ACME.US' and not match.iloc[0].issuer_sentiment_assigned

@pytest.mark.parametrize('kwargs',[dict(known_at='2023-03-31T19:01:00Z'),dict(valid_from='2023-04-01T00:00:00Z'),dict(valid_to=STAMP.isoformat()),dict(alias='Acme')])
def test_future_or_expired_or_fuzzy_alias_does_not_match(kwargs):
    assert match_dated_organizations(records(),aliases(**kwargs))['mentions'].empty

def test_ambiguous_alias_is_unknown_not_two_stock_signals():
    a=pd.concat([aliases(),aliases(symbol='OTHER.US',cik='0000000002')],ignore_index=True)
    result=match_dated_organizations(records(),a);assert result['mentions'].empty and result['unresolved'].iloc[0].reason=='ambiguous'

def test_two_issuers_keep_mentions_but_no_document_sentiment_allocation():
    r=parse_gkg_zip(archive(organizations='ACME HOLDINGS INC;OTHER INC'),STAMP,source_url=URL)
    a=pd.concat([aliases(),aliases(alias='OTHER INC',symbol='OTHER.US',cik='0000000002')],ignore_index=True)
    m=match_dated_organizations(r,a)['mentions'];assert len(m)==2 and not m.issuer_sentiment_assigned.any()

def test_future_records_do_not_change_existing_mentions():
    r=records();a=aliases();expected=match_dated_organizations(r,a)['mentions']
    later=r.copy();later['record_id']='future';later['batch_at']+=pd.Timedelta(days=1);later['available_at']+=pd.Timedelta(days=1)
    actual=match_dated_organizations(pd.concat([r,later],ignore_index=True),a)['mentions']
    pd.testing.assert_frame_equal(expected,actual[actual.record_id.ne('future')].reset_index(drop=True))

def test_same_ticker_conflicting_issuer_intervals_are_ambiguous():
    a=pd.concat([aliases(),aliases(cik='0000000002')],ignore_index=True)
    result=match_dated_organizations(records(),a)
    assert result['mentions'].empty and result['unresolved'].iloc[0].reason=='ambiguous'

def test_duplicate_receipt_cannot_cover_a_missing_batch():
    start=STAMP;end=STAMP+pd.Timedelta(minutes=30);expected=expected_gkg_batches(start,end)
    r=pd.DataFrame(dict(batch_at=[expected[0],expected[0]],http_status=200,parse_status='ok',rows=1,archive_sha256='a'*64))
    with pytest.raises(ValueError):complete_gkg_coverage(r,start,end)

def raw_archive(text):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:z.writestr('batch.csv',text)
    return out.getvalue()

def unzipped(body):
    with zipfile.ZipFile(io.BytesIO(body)) as z:return z.read(z.namelist()[0])

def test_provider_id_collisions_preserve_distinct_articles_and_exact_duplicates_merge():
    first=unzipped(archive());second=first.replace(b'https://example.com/news',b'https://example.com/other')
    r=parse_gkg_zip(raw_archive(first+second+first),STAMP,source_url=URL)
    assert len(r)==2 and r.record_id.is_unique and r.provider_record_id.nunique()==1
    assert r.attrs['provider_id_collisions']==1 and r.attrs['exact_duplicate_rows']==1 and r.attrs['raw_rows']==3

def test_large_unused_gcam_and_invalid_unused_encoding_do_not_modify_selected_fields():
    first=unzipped(archive());fields=first.rstrip(b'\n').split(b'\t');fields[17]=b'X'*150000;fields[26]=b'bad \xb0 source XML'
    r=parse_gkg_zip(raw_archive(b'\t'.join(fields)+b'\n'),STAMP,source_url=URL)
    assert r.iloc[0].organizations=='ACME HOLDINGS INC' and r.attrs['unused_field_encoding_error_rows']==1
    fields[13]=b'bad \xb0 organization'
    with pytest.raises(UnicodeDecodeError):parse_gkg_zip(raw_archive(b'\t'.join(fields)+b'\n'),STAMP,source_url=URL)
