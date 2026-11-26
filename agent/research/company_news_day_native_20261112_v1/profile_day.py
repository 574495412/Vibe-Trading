"""Source-grain/coverage/identity checks;not factor selection or return evidence."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
import numpy as np
import pandas as pd
from backtest.loaders.gdelt_news import match_dated_organizations,normalize_organization,complete_gkg_coverage
H=Path(__file__).resolve().parent;S=H.parent

def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):Path(p).write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n')

def main():
    source=read(H/'capture_repair_completion.json');plan=read(H/'capture_plan_v2.json');assert source['coverage']['coverage_complete']
    frames=[]
    for receipt in source['rows']:
        p=Path(receipt['metadata_path']);assert sha(p)==receipt['metadata_sha256'];frame=pd.read_parquet(p)
        assert frame.archive_sha256.eq(receipt['archive_sha256']).all() and frame.record_id.is_unique
        frames.append(frame)
    records=pd.concat(frames,ignore_index=True);assert records.record_id.is_unique and len(records)==sum(r['rows'] for r in source['rows'])
    primary=[hashlib.sha256((u+'#'+h).encode()).hexdigest() for u,h in zip(records.source_url,records.record_sha256,strict=True)];assert primary==records.record_id.tolist()
    coverage=complete_gkg_coverage(pd.DataFrame(source['rows']),plan['coverage_start_at'],plan['coverage_end_at']);assert coverage==source['coverage']
    header_path=S/'industry_peer_native_20261111_v1/capture_headers_v1.json';headers=read(header_path)
    codes=set(pd.read_csv(S/'high52_momentum_native_20261106_v1/inputs/US/total_return.csv',nrows=0).columns[1:]);assert len(codes)==495
    aliases=[];header_hashes={str(header_path):sha(header_path)}
    for row in headers['rows']:
        assert sha(row['path'])==row['sha256'];header_hashes[row['path']]=row['sha256'];p=row['parsed']
        assert p['cik']==row['cik'] and p['available_at']==row['available_at']
        for member in row['members']:
            symbol=member+'.US'
            if symbol not in codes:continue
            aliases.append(dict(alias=p['filer_name'],symbol=symbol,cik=row['cik'],valid_from=p['available_at'],valid_to=(pd.Timestamp(plan['coverage_end_at'])+pd.Timedelta(minutes=15)).isoformat(),known_at=p['available_at'],source_url=row['url'],source_sha256=row['sha256'],validity_basis='Dated2022anchor candidate only;end is probe boundary,not proven continuous name validity',historical_name_continuity_validated=False))
    alias=pd.DataFrame(aliases);assert set(alias.symbol)==codes and len(alias)==495
    alias.to_csv(H/'runtime_capture_v3/dated_anchor_candidate_aliases.csv',index=False)
    save(H/'alias_source_hashes.json',header_hashes)
    matched=match_dated_organizations(records,alias);mentions=matched['mentions'];mentions.to_csv(H/'runtime_capture_v3/candidate_mentions.csv',index=False);matched['unresolved'].to_csv(H/'runtime_capture_v3/unresolved_alias_mentions.csv',index=False)
    candidates=mentions.merge(records[['record_id','provider_record_id','publisher','document_url','document_tone','themes']],on='record_id',validate='many_to_one')
    assert not candidates.issuer_sentiment_assigned.any() and not candidates.issuer_relevance_validated.any()
    # Latest-source record per exact URL is an additional diagnostic,not a
    # claim that syndicated stories across different URLs are independent.
    article_scope=candidates.drop_duplicates(['symbol','document_url'])
    multi=int(candidates.groupby('record_id').symbol.nunique().gt(1).sum())
    counts=article_scope.groupby('symbol').agg(unique_exact_urls=('document_url','nunique'),publishers=('publisher','nunique')).reset_index()
    counts.to_csv(H/'runtime_capture_v3/candidate_issuer_counts.csv',index=False)
    sample=candidates.sort_values(['symbol','available_at','record_id']).groupby('symbol',sort=True).head(2)
    sample.to_csv(H/'runtime_capture_v3/candidate_review_samples.csv',index=False)
    # Actual source history and future-only anchor mutations do not change
    # already matched data. A small scoped prefix is sufficient for this test.
    pivot=pd.Timestamp(plan['coverage_start_at'])+pd.Timedelta(hours=12);past=records[records.available_at<=pivot];past_m=mentions[pd.to_datetime(mentions.available_at,utc=True)<=pivot]
    pd.testing.assert_frame_equal(match_dated_organizations(past,alias)['mentions'].reset_index(drop=True),past_m.reset_index(drop=True),check_exact=True)
    result=dict(source_window_start=plan['coverage_start_at'],source_window_end=plan['coverage_end_at'],source_batch_coverage=coverage,metadata_rows=len(records),unique_primary_records=records.record_id.nunique(),unique_provider_ids=records.provider_record_id.nunique(),provider_id_duplicate_rows=int(records.provider_record_id.duplicated().sum()),unique_exact_document_urls=records.document_url.nunique(),unique_publishers=records.publisher.nunique(),rows_with_organizations=int(records.organizations.ne('').sum()),original_archive_bytes=sum(r['bytes'] for r in source['rows']),raw_rows=sum(r.get('raw_rows',r['rows']) for r in source['rows']),exact_duplicate_raw_rows=sum(r.get('exact_duplicate_rows',0) for r in source['rows']),unused_field_encoding_error_rows=sum(r.get('unused_field_encoding_error_rows',0) for r in source['rows']),known_historical_filer_anchor_symbols=len(alias),candidate_mention_rows=len(mentions),candidate_article_records=candidates.record_id.nunique(),candidate_exact_urls=article_scope.document_url.nunique(),symbols_with_candidate_mentions=mentions.symbol.nunique(),multiple_issuer_article_records=multi,unresolved_dated_alias_rows=len(matched['unresolved']),past_matching_prefix_invariant=True,candidate_samples_path=str(H/'runtime_capture_v3/candidate_review_samples.csv'),full_495_issuer_relevance_validated=False,historical_name_continuity_validated=False,syndicated_story_deduplication_complete=False,historical_source_first_seen_certified=False,issuer_specific_sentiment=False,complete_account_news_history=False,news_factor_admitted=False,native_return_accounts_added=0,goal_complete=False)
    save(H/'data_quality_result.json',result)
    print(json.dumps(result,indent=2),flush=True)

if __name__=='__main__':main()
