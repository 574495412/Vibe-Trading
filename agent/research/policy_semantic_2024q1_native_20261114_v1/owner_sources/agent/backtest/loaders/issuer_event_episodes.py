"""Latest known reviewed episode disclosures, never certified operative status."""
import pandas as pd

from backtest.loaders.historical_events import _utc
from backtest.loaders.issuer_event_news import issuer_event_news_at, EVENT_DOMAINS
from backtest.loaders.issuer_policy_news import _text, DOCUMENT_FIELDS, RELATION_FIELDS


ASSIGNMENT_FIELDS=('link_id','event_id','version_id','symbol','issuer_id','episode_id',
                   'event_role','role_evidence','qualification_evidence','assignment_known_at')
OUTPUT_FIELDS=('symbol','issuer_id','episode_id','latest_source_available_at','latest_event_id',
               'latest_event_role','latest_disclosures','known_history_event_ids',
               'ambiguous_latest_source_clock','later_unassigned_company_source_count')


def latest_issuer_episode_disclosures_at(documents,relations,source_bodies,assignments,*,
                                        symbol,as_of,lookback_days=90):
    """Group only as-of admitted, explicitly assigned native relationships.

    Assignment clocks are separate and cannot precede their exact annotation.
    Source availability, not retrospective annotation time, chooses the latest
    disclosure. Tied source clocks retain all candidates without a single winner.
    Roles are analyst declarations, not inferred transaction/legal states. A
    later unassigned issuer document is reported; absence never certifies that
    an earlier condition is still operative or has been resolved.
    """
    selected=issuer_event_news_at(documents,relations,source_bodies,
                                  symbol=symbol,as_of=as_of,lookback_days=lookback_days)
    cutoff=_utc([as_of],'decision')[0]
    if not isinstance(assignments,pd.DataFrame)or not set(ASSIGNMENT_FIELDS)<=set(assignments):
        raise ValueError('Explicit episode assignment contract required')
    metadata=assignments.loc[:,ASSIGNMENT_FIELDS].drop_duplicates().copy()
    for field in ASSIGNMENT_FIELDS:
        if field not in {'qualification_evidence','assignment_known_at'}:
            if not metadata[field].map(lambda v:isinstance(v,str)and bool(v.strip())).all():
                raise ValueError('Nonempty episode assignment fields required')
    metadata['assignment_known_at']=_utc(metadata.assignment_known_at,'episode assignment')
    if metadata.duplicated(['link_id','assignment_known_at']).any():
        raise ValueError('Conflicting episode assignment versions')
    link_lookup={r['link_id']:r for r in relations.loc[:,RELATION_FIELDS].drop_duplicates().to_dict('records')}
    doc_lookup={(d['event_id'],d['version_id']):d for d in documents.loc[:,DOCUMENT_FIELDS].drop_duplicates().to_dict('records')}
    texts={}
    for row in metadata.itertuples(index=False):
        link=link_lookup.get(row.link_id)
        if link is None or link['relation']not in EVENT_DOMAINS:
            raise ValueError('Episode assignment requires an exact admitted relationship type')
        if any(getattr(row,f)!=link[f]for f in ['event_id','version_id','symbol','issuer_id']):
            raise ValueError('Episode assignment identity conflicts with annotation')
        if row.assignment_known_at<_utc([link['known_at']],'annotation')[0]:
            raise ValueError('Episode assignment cannot precede annotation')
        if row.role_evidence!=link['relation_evidence']:
            raise ValueError('Role evidence must equal the exact source relation evidence')
        if pd.notna(row.qualification_evidence):
            value=row.qualification_evidence
            if not isinstance(value,str)or not value.strip():raise ValueError('Exact qualification required')
            document=doc_lookup[row.event_id,row.version_id];digest=document['content_sha256']
            if digest not in texts:texts[digest]=_text(source_bodies[digest])
            if ' '.join(value.split())not in texts[digest]:raise ValueError('Exact visible qualification required')
    known=metadata[metadata.assignment_known_at<=cutoff].sort_values('assignment_known_at').drop_duplicates('link_id',keep='last')
    mapping={r['link_id']:r for r in known.to_dict('records')}
    grouped={};unassigned=[];assigned_events={}
    for row in selected[selected.event_association_admitted].to_dict('records'):
        assignment=mapping.get(row['link_id'])
        if assignment is None:unassigned.append(row['event_id']);continue
        key=(row['symbol'],row['issuer_id'],assignment['episode_id'])
        record={**row,'event_role':assignment['event_role'],
                'qualification_evidence':assignment['qualification_evidence'],
                'assignment_known_at':assignment['assignment_known_at']}
        grouped.setdefault(key,[]).append(record);assigned_events[row['event_id']]=key
    output=[]
    for (ticker,issuer,episode),history in sorted(grouped.items()):
        history.sort(key=lambda r:(r['available_at'],r['event_id']))
        latest_time=max(r['available_at']for r in history)
        latest=[r for r in history if r['available_at']==latest_time]
        later=sum(1 for r in selected.to_dict('records')if r['available_at']>latest_time
                  and r['event_id']not in assigned_events)
        output.append(dict(symbol=ticker,issuer_id=issuer,episode_id=episode,
            latest_source_available_at=latest_time,
            latest_event_id=latest[0]['event_id']if len(latest)==1 else None,
            latest_event_role=latest[0]['event_role']if len(latest)==1 else None,
            latest_disclosures=latest,known_history_event_ids=[r['event_id']for r in history],
            ambiguous_latest_source_clock=len(latest)>1,later_unassigned_company_source_count=later))
    result=pd.DataFrame(output,columns=OUTPUT_FIELDS)
    result.attrs.update(as_of=cutoff.isoformat(),lookback_days=lookback_days,
        coverage_complete=False,operative_status_certified=False,semantic_classification_certified=False,
        roles_are_analyst_declared=True,admitted_relations_without_known_assignment=len(unassigned),
        unassigned_event_ids=sorted(unassigned),selected_source_rows=len(selected),no_news_absence_inferred=False)
    return result
