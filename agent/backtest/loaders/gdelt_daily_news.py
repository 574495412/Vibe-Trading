"""Local native daily GKG1.0 compatibility input,not the15minute multilingual feed.

Features are literal visibility/tone of frozen historical names. They do not
certify company-specific news relevance,current names or sentiment causality.
"""
from __future__ import annotations
import hashlib,io,math,re,zipfile
import pandas as pd
from backtest.loaders.gdelt_news import normalize_organization
from backtest.loaders.historical_events import _utc

DAILY_FIELDS=('DATE','NUMARTS','COUNTS','THEMES','LOCATIONS','PERSONS','ORGANIZATIONS','TONE','CAMEOEVENTIDS','SOURCES','SOURCEURLS')


def daily_available_at(day):
    """Conditional source schedule: next UTC day12:00,not first-seen proof.

    Published daily by06:00EST(11:00UTC),plus one modeled processing hour.
    No claim that Last-Modified certifies historical publication or availability.
    """
    date=pd.Timestamp(day)
    if date.tzinfo is not None or date!=date.normalize():raise ValueError('Naive UTC calendar-day label required')
    return date.tz_localize('UTC')+pd.Timedelta(days=1,hours=12)


def latest_admitted_daily_day(cutoff):
    stamp=pd.Timestamp(cutoff)
    if pd.isna(stamp) or stamp.tzinfo is None:raise ValueError('Explicit decision clock required')
    stamp=stamp.tz_convert('UTC');candidate=stamp.tz_localize(None).normalize()-pd.Timedelta(days=1)
    if daily_available_at(candidate)>stamp:candidate-=pd.Timedelta(days=1)
    return candidate


def frozen_name_daily_inputs(body,day,aliases,*,source_url,maximum_uncompressed_bytes=512*1024*1024):
    """Validate the full file;reduce single-issuer namesets to declared features.

    Alias rows require name,symbol,known_at,source_sha256. Names are fixed by
    2022-12-31 and must be known before that cutoff. Shared aliases across
    different symbols remain unresolved;their symbols get unknown features.
    One same-metadata nameset is one attention unit regardless of NUMARTS or
    publisher multiplicity. Tone is the equal-nameset mean,not issuer sentiment.
    The file's clusters are not certified independent syndicated stories.
    """
    date=pd.Timestamp(day);available=daily_available_at(date);label=date.strftime('%Y%m%d')
    expected='https://data.gdeltproject.org/gkg/'+label+'.gkg.csv.zip'
    if source_url!=expected or not isinstance(body,bytes) or not body:raise ValueError('Exact daily archive and nonempty bytes required')
    if not {'alias','symbol','known_at','source_sha256'}<=set(aliases) or aliases.empty:raise ValueError('Frozen historical alias contract required')
    table=aliases.copy();table['normalized']=table.alias.map(normalize_organization)
    known=_utc(table.known_at,'frozen alias knowledge')
    if known.isna().any() or (known>pd.Timestamp('2022-12-31T23:59:59Z')).any() or (known>available).any():raise ValueError('Only pre2023known static aliases admitted')
    if table.normalized.eq('').any() or not table.source_sha256.str.fullmatch('[0-9a-f]{64}').all():raise ValueError('Valid frozen alias provenance required')
    groups=table.groupby('normalized').symbol.agg(lambda s:tuple(sorted(set(s))))
    ambiguous={symbol for symbols in groups if len(symbols)>1 for symbol in symbols}
    mapping={name:symbols[0] for name,symbols in groups.items() if len(symbols)==1}
    symbols=sorted(table.symbol.unique());counts={s:0 for s in symbols};tones={s:[] for s in symbols};seen=set();rows=[]
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files=archive.infolist()
        if len(files)!=1 or files[0].is_dir() or files[0].file_size>maximum_uncompressed_bytes:raise ValueError('One bounded daily member required')
        raw=archive.read(files[0])
    lines=raw.split(b'\n')
    if not lines or lines[0].rstrip(b'\r').split(b'\t')!=[s.encode() for s in DAILY_FIELDS]:raise ValueError('Exact daily11column header required')
    nrows=0;duplicate_rows=0;multi=0;unmatched=0;matched=0;article_units=0;selected_urls=set();source_publishers=set()
    # Normalize each unique entity once;do not construct millions of pandas
    # frames or infer new brand aliases from the observed corpus.
    entity_cache={}
    for line in lines[1:]:
        if not line:continue
        line=line.removesuffix(b'\r');fields=line.split(b'\t');nrows+=1
        if len(fields)!=11 or fields[0]!=label.encode():raise ValueError('Complete expected daily rows required')
        digest=hashlib.sha256(line).hexdigest()
        if digest in seen:duplicate_rows+=1;continue
        seen.add(digest)
        n=fields[1].decode('ascii')
        if not n.isdigit() or int(n)<1:raise ValueError('Positive source article multiplicity required')
        tone=fields[7].decode('ascii').split(',')
        if len(tone)!=6:raise ValueError('Daily GKG1.0 requires six tone dimensions')
        numbers=[float(t) for t in tone]
        if not all(math.isfinite(t) for t in numbers) or not -100<=numbers[0]<=100:raise ValueError('Finite document-tone measurements required')
        organizations=fields[6].decode('utf-8',errors='strict');hits=set();has_ambiguous=False
        for entity in set(filter(None,organizations.split(';'))):
            if entity not in entity_cache:
                normalized=normalize_organization(entity);entity_cache[entity]=(mapping.get(normalized),normalized in groups and len(groups[normalized])>1)
            symbol,is_ambiguous=entity_cache[entity];has_ambiguous|=is_ambiguous
            if symbol:hits.add(symbol)
        if not hits:unmatched+=1;continue
        matched+=1
        if len(hits)!=1 or has_ambiguous:multi+=1;continue
        symbol=next(iter(hits));counts[symbol]+=1;tones[symbol].append(numbers[0])
        publishers=fields[9].decode('utf-8',errors='strict');urls=fields[10].decode('utf-8',errors='strict');themes=fields[3].decode('utf-8',errors='strict')
        article_units+=int(n);selected_urls.update(filter(None,urls.split('<UDIV>')));source_publishers.update(filter(None,publishers.split(';')))
        rows.append(dict(record_sha256=digest,symbol=symbol,source_numarts=int(n),document_tone=numbers[0],organizations=organizations,themes=themes,publishers=publishers,source_urls=urls))
    if not nrows:raise ValueError('Empty archive is unknown coverage,not zero news')
    frame=pd.DataFrame(dict(nameset_count=[counts[s] if s not in ambiguous else float('nan') for s in symbols],nameset_tone_sum=[sum(tones[s]) if s not in ambiguous else float('nan') for s in symbols]),index=pd.Index(symbols,name='symbol'))
    return dict(features=frame,selected=pd.DataFrame(rows,columns=['record_sha256','symbol','source_numarts','document_tone','organizations','themes','publishers','source_urls']),audit=dict(source_day=label,available_at=available.isoformat(),source_rows=nrows,unique_raw_namesets=len(seen),duplicate_raw_namesets=duplicate_rows,matched_namesets=matched,single_name_namesets=len(rows),multi_or_ambiguous_name_namesets=multi,unmatched_namesets=unmatched,ambiguous_symbols=sorted(ambiguous),selected_source_article_multiplicity=article_units,selected_unique_exact_urls=len(selected_urls),selected_publishers=len(source_publishers),archive_sha256=hashlib.sha256(body).hexdigest(),historical_first_seen_certified=False,semantic_company_news_relevance_validated=False,source_contract='Daily1.0 static-name namesets;not15minute2.1 or full-text issuer sentiment'))
