"""Local original-statement text inputs and causal prefix novelty.

Cosine and log(N/df) weighting reference Fed2015;tokenization differs from the
paper's full stemming/phrase/stopword pipeline. No hawkish/dovish or sentiment
classification is inferred. No account returns or trades are computed here.
"""
from collections import Counter
import hashlib
import math
import re
import unicodedata

from bs4 import BeautifulSoup
import numpy as np
import pandas as pd

from backtest.loaders.filing_windows import admitted_filing_windows
from backtest.loaders.historical_events import _utc


def statement_text(body, *, source_sha256, published_at):
    if not isinstance(body,bytes) or not body or hashlib.sha256(body).hexdigest()!=source_sha256:
        raise ValueError('Original statement bytes and matching hash required')
    stamp=pd.Timestamp(published_at)
    if pd.isna(stamp) or stamp.tzinfo is None:
        raise ValueError('Explicit published statement clock required')
    soup=BeautifulSoup(body,'html.parser');display=soup.select_one('.article__time')
    if display is None or pd.Timestamp(display.get_text(strip=True)).date()!=stamp.tz_convert('America/New_York').date():
        raise ValueError('Displayed original statement date mismatch')
    page=' '.join(soup.stripped_strings)
    clock=re.search(r'For release at (\d{1,2}):(\d{2})\s*p\.m\.\s+(E[DS]T)',page)
    local=stamp.tz_convert('America/New_York')
    if clock is None or (local.hour,local.minute,local.tzname())!=(int(clock[1])%12+12,int(clock[2]),clock[3]):
        raise ValueError('Explicit original release clock mismatch')
    candidates=soup.select('div.col-xs-12.col-sm-8.col-md-8')
    candidates=[d for d in candidates if 'federal funds rate' in d.get_text(' ',strip=True).lower()]
    if len(candidates)!=1:raise ValueError('One original policy main-text container required')
    paragraphs=[];voting=False;boundary=False
    for p in candidates[0].find_all('p'):
        text=' '.join(p.stripped_strings)
        # Some original2026releases put the vote in an introductory paragraph
        # instead of an after-statement roster. Both carry voting information
        # that this text contract excludes; neither format loses the event.
        if re.match(r'^The Federal Open Market Committee approved the following statement for release by a \d+\s*[–-]\s*\d+ vote:',text):
            voting=True;continue
        if re.match(r'^Voting\s+(?:for|against|on)',text,re.I):voting=True;boundary=True;break
        if re.match(r'^(?:For media inquiries|Implementation Note)',text):boundary=True;break
        if text:paragraphs.append(text)
    if not voting or not boundary or len(paragraphs)<2 or not any('federal funds rate' in p.lower() for p in paragraphs):
        raise ValueError('Main policy paragraphs and explicit excluded voting boundary required')
    text='\n\n'.join(paragraphs)
    return dict(text=text,text_sha256=hashlib.sha256(text.encode()).hexdigest(),paragraphs=len(paragraphs),voting_and_later_boilerplate_excluded=True)


def expanding_statement_novelty(documents):
    """Freeze each event's novelty using only its released document prefix."""
    required={'event_id','available_at','text'}
    if (not isinstance(documents,pd.DataFrame) or not required<=set(documents)
            or documents.empty or documents.event_id.duplicated().any()):
        raise ValueError('Unique chronological statement identities required')
    available=_utc(documents.available_at,'statement availability')
    if not available.is_unique or not available.is_monotonic_increasing:
        raise ValueError('Strictly ordered available statement clocks required')
    previous=None;df=Counter();rows=[]
    for i,row in enumerate(documents.to_dict('records')):
        if not isinstance(row['text'],str) or not row['text'].strip():raise ValueError('Nonempty original text required')
        text=unicodedata.normalize('NFKC',row['text']).lower()
        counts=Counter(re.findall(r'[a-z]+',text))
        if not counts:raise ValueError('Nonempty alphabetic word vocabulary required')
        df.update(counts.keys());n=i+1;similarity=raw_similarity=float('nan')
        if previous is not None:
            words=sorted(set(previous)|set(counts));idf={w:math.log(n/df[w]) for w in words}
            a=[previous[w]*idf[w] for w in words];b=[counts[w]*idf[w] for w in words]
            den=math.sqrt(math.fsum(v*v for v in a)*math.fsum(v*v for v in b))
            if den>0:similarity=min(1.,max(0.,math.fsum(x*y for x,y in zip(a,b))/den))
            den=math.sqrt(sum(v*v for v in previous.values())*sum(v*v for v in counts.values()))
            raw_similarity=sum(previous[w]*counts[w] for w in words)/den
        rows.append(dict(event_id=row['event_id'],available_at=available[i],prefix_documents=n,
                         token_count=sum(counts.values()),vocabulary_size=len(df),cosine=similarity,
                         novelty=1-similarity if math.isfinite(similarity) else float('nan'),raw_cosine=raw_similarity))
        previous=counts
    return pd.DataFrame(rows)


def admitted_statement_windows(events,session_closes,decision_closes,*,reaction_closes=5):
    """Owning native filing-window admission, with one modeled processing lag."""
    required={'event_id','published_at','available_at','novelty','source_url','content_sha256'}
    if not required<=set(events) or events.event_id.duplicated().any():raise ValueError('Unique sourced statement events required')
    frame=events.copy();frame['published_at']=_utc(frame.published_at,'statement publication');frame['available_at']=_utc(frame.available_at,'statement availability')
    if (frame.available_at<frame.published_at).any():raise ValueError('Publication must precede availability')
    records=[];lookup={}
    for event in frame.to_dict('records'):
        weight=event['novelty']
        if not math.isfinite(weight):continue
        if not 0<=weight<=1 or not event['source_url'] or not re.fullmatch('[0-9a-f]{64}',event['content_sha256']):raise ValueError('Known bounded novelty and source provenance required')
        identity=str(int.from_bytes(hashlib.sha256(event['event_id'].encode()).digest(),'big'))
        lookup[identity]=event;records.append(dict(stock_code='FOMC',news_id=identity,language='en',release_utc=event['available_at'].isoformat()))
    native=admitted_filing_windows(records,session_closes=session_closes,decision_clocks=decision_closes,reaction_closes=reaction_closes,lag=pd.Timedelta(0),max_age=pd.Timedelta(days=365))
    windows=[];seen=set()
    for w in native['windows']:
        key=tuple(w['sessions'])
        if key in seen:raise ValueError('Duplicate reaction window cannot gain duplicate weight')
        seen.add(key);e=lookup[w['news_id']]
        windows.append(dict(event_id=e['event_id'],sessions=w['sessions'],available_at=e['available_at'].isoformat(),completion_at=w['window_close_utc'],novelty=float(e['novelty']),source_url=e['source_url'],content_sha256=e['content_sha256']))
    return dict(windows=windows,unfinished=native['skipped'],owner='backtest.loaders.filing_windows.admitted_filing_windows',historical_first_seen_certified=False)
