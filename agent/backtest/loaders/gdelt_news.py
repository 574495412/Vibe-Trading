"""Local native GKG2.1 source admission and dated exact-name matching.

No sentiment model, stock factor, fitted return or funded account calculation.
GKG batch clocks plus an explicit lag are conditional availability assumptions.
"""
from __future__ import annotations
import csv,hashlib,io,math,re,unicodedata,zipfile
import pandas as pd
from backtest.loaders.historical_events import _utc

GKG_FIELDS=('record_id','date','source_collection','source_common_name','document_url','counts','enhanced_counts','themes','enhanced_themes','locations','enhanced_locations','persons','enhanced_persons','organizations','enhanced_organizations','tone','enhanced_dates','gcam','sharing_image','related_images','social_image_embeds','social_video_embeds','quotations','all_names','amounts','translation_info','extras')
RECORD_COLUMNS=('record_id','provider_record_id','batch_at','available_at','publisher','document_url','organizations','enhanced_organizations','themes','document_tone','source_url','archive_sha256','record_sha256')


def _stamp(value):
    stamp=pd.Timestamp(value)
    if pd.isna(stamp) or stamp.tzinfo is None:raise ValueError('Explicit timezone-aware source clock required')
    return stamp.tz_convert('UTC')


def expected_gkg_batches(start_at,end_at,*,availability_lag=pd.Timedelta(hours=1)):
    """Fifteen-minute source buckets whose modeled availability covers (start,end]."""
    start,end=_stamp(start_at),_stamp(end_at)
    if pd.isna(availability_lag) or availability_lag<pd.Timedelta(0) or end<=start:raise ValueError('Ordered coverage bounds and nonnegative lag required')
    if any(t!=t.floor('15min') for t in [start,end]) or availability_lag%pd.Timedelta(minutes=15):raise ValueError('Exact15minute grid required')
    return pd.date_range(start-availability_lag+pd.Timedelta(minutes=15),end-availability_lag,freq='15min')


def parse_gkg_zip(body,batch_at,*,source_url,availability_lag=pd.Timedelta(hours=1),maximum_uncompressed_bytes=256*1024*1024):
    """Validate the whole batch before returning selected, unchanged metadata.

    SHA256 retains identity of both the fetched archive and each original record.
    Article publication instants and historical file-first-seen are not certified.
    Document-wide GKG tone must not be labeled issuer-specific sentiment.
    """
    stamp=_stamp(batch_at);label=stamp.strftime('%Y%m%d%H%M%S')
    expected='https://data.gdeltproject.org/gdeltv2/'+label+'.gkg.csv.zip'
    if source_url!=expected or stamp!=stamp.floor('15min') or not isinstance(body,bytes) or not body:raise ValueError('Exact GKG source,batch and nonempty archive required')
    if pd.isna(availability_lag) or availability_lag<pd.Timedelta(0):raise ValueError('Nonnegative declared availability lag required')
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        members=archive.infolist()
        if len(members)!=1 or members[0].is_dir() or members[0].file_size>maximum_uncompressed_bytes:raise ValueError('One bounded GKG member required')
        content=archive.read(members[0])
    archive_hash=hashlib.sha256(body).hexdigest();seen=set();records=[];raw_rows=0;exact_duplicates=0;unused_encoding_errors=0
    # GKG is unquoted tab-separated data. Large unused GCAM/XML fields must not
    # inherit Python csv's128KiB field cap or contaminate selected UTF8 fields.
    selected=('record_id','date','source_collection','source_common_name','document_url','organizations','enhanced_organizations','themes','tone')
    for line in content.split(b'\n'):
        if not line:continue
        line=line.removesuffix(b'\r');row=line.split(b'\t');raw_rows+=1
        if len(row)!=len(GKG_FIELDS):raise ValueError('GKG2.1 requires27 fields')
        fields=dict(zip(GKG_FIELDS,row,strict=True));value={key:fields[key].decode('utf-8',errors='strict') for key in selected};identity=value['record_id']
        if value['date']!=label or not re.fullmatch(label+r'-(?:T)?\d+',identity):raise ValueError('Cross-batch provider identity')
        try:line.decode('utf-8',errors='strict')
        except UnicodeDecodeError:unused_encoding_errors+=1
        record_hash=hashlib.sha256(line).hexdigest()
        record_key=hashlib.sha256((source_url+'#'+record_hash).encode()).hexdigest()
        # The historical provider ID can collide across DIFFERENT articles.
        # Preserve it as provenance; hash the exact source record for identity.
        if record_key in seen:exact_duplicates+=1;continue
        seen.add(record_key)
        if value['source_collection']!='1' or not value['document_url'].startswith(('http://','https://')):raise ValueError('Only web-article source batches admitted')
        parts=value['tone'].split(',')
        if len(parts)!=7:raise ValueError('Seven source tone/word-count values required')
        measures=[float(x) for x in parts]
        if not all(math.isfinite(x) for x in measures) or not -100<=measures[0]<=100 or measures[-1]<0:raise ValueError('Invalid document tone measurements')
        records.append(dict(record_id=record_key,provider_record_id=identity,batch_at=stamp,available_at=stamp+availability_lag,publisher=value['source_common_name'],document_url=value['document_url'],organizations=value['organizations'],enhanced_organizations=value['enhanced_organizations'],themes=value['themes'],document_tone=measures[0],source_url=source_url,archive_sha256=archive_hash,record_sha256=record_hash))
    if not records:raise ValueError('An empty/malformed archive is unknown coverage,not zero news')
    result=pd.DataFrame(records,columns=RECORD_COLUMNS)
    result.attrs.update(raw_rows=raw_rows,exact_duplicate_rows=exact_duplicates,provider_id_collisions=int(result.provider_record_id.duplicated().sum()),unused_field_encoding_error_rows=unused_encoding_errors)
    return result


def complete_gkg_coverage(receipts,start_at,end_at,*,availability_lag=pd.Timedelta(hours=1)):
    """Transport/parse completeness of declared source buckets,not all news media."""
    expected=expected_gkg_batches(start_at,end_at,availability_lag=availability_lag)
    if not {'batch_at','http_status','parse_status','rows','archive_sha256'}<=set(receipts):raise ValueError('Per-batch source receipts required')
    frame=receipts.copy();frame['batch_at']=_utc(frame.batch_at,'batch')
    if frame.batch_at.duplicated().any() or not frame.batch_at.isin(expected).all():raise ValueError('Unique expected batch receipts required')
    accepted=frame.http_status.eq(200)&frame.parse_status.eq('ok')&pd.to_numeric(frame.rows,errors='coerce').gt(0)&frame.archive_sha256.fillna('').str.fullmatch('[0-9a-f]{64}')
    good=pd.DatetimeIndex(frame.loc[accepted,'batch_at']);missing=expected.difference(good)
    return dict(expected_batches=len(expected),accepted_batches=len(good),missing_batches=[t.isoformat() for t in missing],coverage_complete=not len(missing),source_scope='Declared GKG web archive buckets only',historical_first_seen_certified=False,availability_lag_seconds=availability_lag.total_seconds())


def normalize_organization(value):
    """Case/punctuation normalization only; never invent a brand or ticker alias."""
    return re.sub(r'[^\w]+',' ',unicodedata.normalize('NFKC',str(value)).casefold(),flags=re.UNICODE).strip()


def match_dated_organizations(records,aliases):
    """Exact names with half-open historical validity and a separate known clock.

    Multiple symbols for one alias remain ambiguous. Different resolved issuers
    in one article are all retained as mentions; document tone remains unassigned.
    These are candidate mentions,not validated article relevance or sentiment.
    """
    required={'alias','symbol','cik','valid_from','valid_to','known_at','source_url','source_sha256'}
    if not required<=set(aliases) or not {'record_id','batch_at','available_at','organizations'}<=set(records):raise ValueError('Dated alias and source-record contracts required')
    a=aliases.copy()
    for key in ['valid_from','valid_to','known_at']:a[key]=_utc(a[key],key)
    if (a.valid_to<=a.valid_from).any() or a[['alias','symbol','cik','source_url']].isna().any().any() or not a.source_sha256.str.fullmatch('[0-9a-f]{64}').all():raise ValueError('Valid dated identity provenance required')
    a['normalized']=a.alias.map(normalize_organization)
    if a.normalized.eq('').any() or a.symbol.eq('*').any():raise ValueError('Nonempty company-specific aliases required')
    batch=_utc(records.batch_at,'record batch');available=_utc(records.available_at,'record availability')
    if (available<batch).any():raise ValueError('Record availability cannot precede batch clock')
    groups={key:group for key,group in a.groupby('normalized')}
    matches={};mentions=[];unresolved=[]
    for (_,record),at,known in zip(records.iterrows(),batch,available,strict=True):
        for entity in sorted(set(filter(None,str(record.organizations).split(';')))):
            normalized=normalize_organization(entity);all_alias=groups.get(normalized)
            if all_alias is None:continue
            key=(at.value,normalized)
            if key not in matches:matches[key]=all_alias[(all_alias.valid_from<=at)&(at<all_alias.valid_to)&(all_alias.known_at<=at)]
            eligible=matches[key]
            symbols=sorted(eligible.symbol.unique())
            identities=eligible[['symbol','cik']].drop_duplicates()
            if len(identities)!=1:
                unresolved.append(dict(record_id=record.record_id,organization=entity,reason='ambiguous' if len(identities)>1 else 'outside_valid_or_known_interval'))
                continue
            row=eligible[eligible.symbol.eq(symbols[0])].sort_values('known_at').iloc[-1]
            mentions.append(dict(record_id=record.record_id,symbol=symbols[0],cik=row.cik,organization=entity,available_at=known,alias_source_url=row.source_url,alias_source_sha256=row.source_sha256,issuer_relevance_validated=False,issuer_sentiment_assigned=False))
    fields=['record_id','symbol','cik','organization','available_at','alias_source_url','alias_source_sha256','issuer_relevance_validated','issuer_sentiment_assigned']
    return dict(mentions=pd.DataFrame(mentions,columns=fields).drop_duplicates(['record_id','symbol']),unresolved=pd.DataFrame(unresolved,columns=['record_id','organization','reason']))
