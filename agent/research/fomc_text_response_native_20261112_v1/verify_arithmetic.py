"""Independent source/text/price/window arithmetic,never an account simulator."""
from collections import Counter
import math
from pathlib import Path
import re
import unicodedata

from lxml import html
import numpy as np
import pandas as pd

from common import HERE,read,save,sha


def panel(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    out=HERE/'runtime/inputs_recent';events=pd.read_csv(out/'statement_events.csv')
    df=Counter();previous=None;max_novelty_error=0.;text_tokens=0
    for i,row in events.iterrows():
        source=Path(row.source_path);assert sha(source)==row.content_sha256
        tree=html.fromstring(source.read_bytes())
        container=tree.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," col-sm-8 ") and contains(concat(" ",normalize-space(@class)," ")," col-md-8 ")]')
        container=[d for d in container if 'federal funds rate' in d.text_content().lower()];assert len(container)==1
        paragraphs=[]
        for node in container[0].xpath('.//p'):
            text=' '.join(' '.join(node.xpath('.//text()')).split())
            if text.startswith('The Federal Open Market Committee approved the following statement for release by a '):continue
            if text.startswith(('Voting ','For media inquiries','Implementation Note')):break
            if text:paragraphs.append(text)
        tokens=re.findall('[a-z]+',unicodedata.normalize('NFKC',' '.join(paragraphs)).lower())
        native_tokens=re.findall('[a-z]+',unicodedata.normalize('NFKC',row.text).lower())
        assert tokens==native_tokens;counts=Counter(tokens);df.update(counts);text_tokens+=len(tokens)
        # Independent df counts include document presence,not token frequency.
        # Rebuild from previously reconciled source counters for explicit audit.
        if i==0:corpus=[]
        corpus.append(counts)
        presence={w:sum(w in doc for doc in corpus) for w in set().union(*(set(d) for d in corpus))}
        if previous is None:assert pd.isna(row.novelty)
        else:
            words=sorted(set(previous)|set(counts));idf=np.log(np.array([(i+1)/presence[w] for w in words]))
            a=np.array([previous[w] for w in words])*idf;b=np.array([counts[w] for w in words])*idf
            den=float(np.linalg.norm(a)*np.linalg.norm(b))
            if not den:assert pd.isna(row.novelty)
            else:
                value=1-float(np.dot(a,b)/den);error=abs(value-row.novelty);max_novelty_error=max(max_novelty_error,error);assert error<2e-12
        previous=counts
    parent=HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history'
    price=panel(parent/'price.csv');mask=panel(parent/'nonordinary.csv').astype(bool)
    market=panel(HERE.parent/'source_strategy_rd_20261106_v1/inputs/SPY.US.csv').close.reindex(price.index)
    responses=panel(out/'event_responses.csv');windows=read(out/'window_manifest.json')['windows'];counts=0;max_response_error=0.
    for w in windows:
        span=pd.DatetimeIndex(w['sessions']);start,end=span[0],span[-1]
        assert len(span)==5 and np.all(np.diff(price.index.get_indexer(span))==1)
        assert pd.Timestamp(w['available_at'])<=pd.Timestamp(w['completion_at'])
        for symbol in price.columns:
            values=price.loc[span,symbol].to_numpy();valid=np.isfinite(values).all() and (values>0).all() and not mask.loc[span,symbol].any()
            observed=responses.at[end,symbol]
            if not valid:assert not math.isfinite(observed)
            else:
                expected=price.at[end,symbol]/price.at[start,symbol]-market.loc[end]/market.loc[start]
                error=abs(expected-observed);max_response_error=max(max_response_error,error);assert error<1e-12
            counts+=1
    # Explicit scalar per-stock history sums,not the owning aggregation helper.
    from exchange_calendars import get_calendar
    cal=get_calendar('XNYS');fields={k:panel(out/(k+'.csv')) for k in ['weighted_sum','weight_sum','unweighted_sum','complete_windows']}
    checked=0;max_moment_error=0.
    for date in fields['weighted_sum'].index:
        cutoff=cal.session_close(date);eligible=[w for w in windows if cutoff-pd.Timedelta(days=365)<=pd.Timestamp(w['available_at'])<=pd.Timestamp(w['completion_at'])<=cutoff]
        for symbol in price.columns:
            values=[(responses.at[pd.Timestamp(w['sessions'][-1]),symbol],w['novelty']) for w in eligible]
            values=[(v,w) for v,w in values if math.isfinite(v)]
            expected=dict(weighted_sum=sum(v*w for v,w in values),weight_sum=sum(w for v,w in values),unweighted_sum=sum(v for v,w in values),complete_windows=len(values))
            for key,value in expected.items():
                error=abs(fields[key].at[date,symbol]-value);max_moment_error=max(max_moment_error,error);assert error<1e-12;checked+=1
    # All corpus/doc hashes remain source-derived;the prior input failure and
    # explicit2026format support happened before any financial account.
    result=dict(source_documents=len(events),independent_lxml_tokens=text_tokens,stock_event_response_states=counts,stock_decision_moment_cells=checked,max_novelty_absolute_error=max_novelty_error,max_response_absolute_error=max_response_error,max_moment_absolute_error=max_moment_error,all_match=True,funded_returns_computed=False)
    save(HERE/'independent_verification.json',result);print(result,flush=True)


if __name__=='__main__':main()
