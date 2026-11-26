"""Reviewed issuer repurchase-disclosure terms over the native news reader.

This validates source/annotation/terms clocks and exact reviewed spans. It is
not an automated classifier, a complete news feed or an execution ledger.
"""
from datetime import datetime,date
import re
import pandas as pd
from backtest.loaders.historical_events import _utc
from backtest.loaders.issuer_event_news import issuer_event_news_at

TERMS_FIELDS=('link_id','terms_known_at','authorization_state','program_change','instrument_scope',
    'authorization_date','authorization_date_text','effective_date','effective_date_text',
    'terms_evidence','completion_status')
STATES={'current_authorization_disclosure','historical_authorization_execution','unresolved'}
CHANGES={'additional','increase','new','replacement','extension','increase_and_extension',
    'replacement_with_carryover','unspecified','not_current'}
SCOPES={'common_equity','ordinary_equity_and_CDI','issuer_share_program_unspecified'}
SCOPES=SCOPES|{'ordinary_equity','other_entity_or_instrument'}
EFFECT_FIELDS=('effectiveness_status','effectiveness_evidence')
EFFECT_STATES={'not_classified','deferred_or_contingent','disclosed_immediate',
    'disclosed_after_close','mixed_immediate_and_conditional'}


def _date_pair(value,text,evidence):
    missing=pd.isna(value);text_missing=pd.isna(text)
    if missing and text_missing:return None
    if missing or text_missing or not isinstance(value,str)or not isinstance(text,str)or text not in evidence:
        raise ValueError('Explicit date and exact source date text required,or both unknown')
    parsed=date.fromisoformat(value)
    if parsed.isoformat()!=value:raise ValueError('Canonical date required')
    if datetime.strptime(text,'%B %d, %Y').date()!=parsed:
        raise ValueError('Declared source date text disagrees with date')
    return parsed


def issuer_repurchase_news_at(documents,relations,terms,source_bodies,*,symbol,as_of,lookback_days=30):
    """Project reviewed terms only after both relation and terms are available.

    Parent issuer news is not proof that a particular security class was
    purchased. Unknown authorization/effective dates stay unknown. Current
    authorization, existing-plan execution updates and actual completed
    repurchases are distinct; this interface certifies no completed purchases.
    """
    cutoff=_utc([as_of],'as_of')[0]
    if not isinstance(terms,pd.DataFrame)or set(terms.columns)not in [set(TERMS_FIELDS),set(TERMS_FIELDS+EFFECT_FIELDS)]:
        raise ValueError('Exact reviewed repurchase terms schema required;no executed amount fields')
    enriched=set(EFFECT_FIELDS)<=set(terms)
    table=terms.drop_duplicates().copy()
    if table.link_id.duplicated().any()or not table.link_id.map(lambda x:isinstance(x,str)and bool(x)).all():
        raise ValueError('One immutable terms row per review link required')
    table['terms_known_at']=_utc(table.terms_known_at,'terms availability')
    if (not table.authorization_state.isin(STATES).all()or not table.program_change.isin(CHANGES).all()
            or not table.instrument_scope.isin(SCOPES).all()or not table.completion_status.eq('not_certified').all()):
        raise ValueError('Explicit reviewed authorization class/scope and uncertified execution required')
    # The owning native reader validates all exact bodies, issuer bindings,
    # annotation IDs, document revisions and both source/review clocks.
    result=issuer_event_news_at(documents,relations,source_bodies,symbol=symbol,as_of=cutoff,lookback_days=lookback_days)
    links=relations.drop_duplicates().set_index('link_id')
    docs=documents.drop_duplicates().set_index(['event_id','version_id'])
    for row in table.itertuples(index=False):
        if row.link_id not in links.index:raise ValueError('Terms require an existing reviewed source link')
        link=links.loc[row.link_id]
        if link.relation!='direct_business_subject':raise ValueError('Repurchase terms require direct issuer business evidence')
        if ((row.authorization_state=='current_authorization_disclosure'and row.program_change=='not_current')
                or (row.authorization_state=='historical_authorization_execution'and row.program_change!='not_current')):
            raise ValueError('Current/historical authorization and program-change fields must agree')
        if row.authorization_state=='current_authorization_disclosure'and row.instrument_scope=='other_entity_or_instrument':
            raise ValueError('Other-entity rights cannot be a current issuer repurchase authorization')
        if row.terms_known_at<_utc([link.known_at],'review availability')[0]:raise ValueError('Terms cannot precede review')
        if not isinstance(row.terms_evidence,str)or not row.terms_evidence or ' '.join(row.terms_evidence.split())not in' '.join(link.relation_evidence.split()):
            raise ValueError('Exact reviewed terms evidence required')
        evidence=row.terms_evidence
        if row.program_change in {'extension','increase_and_extension'}and (
                row.authorization_state!='current_authorization_disclosure'
                or not re.search(r'\bexten(?:d\w*|sion\w*)\b',evidence,re.I)
                or not re.search(r'\b(?:existing|current|previous(?:ly)?)\b|\bremains available\b',evidence,re.I)):
            raise ValueError('Extension requires a current reviewed extension of an existing program')
        if row.program_change=='increase_and_extension'and not re.search(r'\bincreas\w*\b',evidence,re.I):
            raise ValueError('Combined increase and extension requires both terms')
        if row.program_change=='replacement_with_carryover'and (
                row.authorization_state!='current_authorization_disclosure'
                or not re.search(r'\b(?:replac\w*|supersed\w*)\b',evidence,re.I)
                or not re.search(r'\bexcept\b',evidence,re.I)
                or not re.search(r'\b(?:previous|prior)\b',evidence,re.I)
                or not re.search(r'\bmay\s+continue\b',evidence,re.I)):
            raise ValueError('Carryover replacement requires an explicit prior-program continuation exception')
        if row.instrument_scope=='common_equity'and not re.search(r'common\s+(?:stock|shares)',evidence,re.I):
            raise ValueError('Explicit common equity evidence required')
        if row.instrument_scope=='ordinary_equity_and_CDI'and not(re.search(r'ordinary\s+shares',evidence,re.I)and re.search(r'\bCDIs?\b',evidence,re.I)):
            raise ValueError('Explicit ordinary equity and CDI scope required')
        if row.instrument_scope=='ordinary_equity'and not re.search(r'ordinary\s+shares',evidence,re.I):
            raise ValueError('Explicit ordinary equity evidence required')
        if enriched:
            status=row.effectiveness_status;span=row.effectiveness_evidence
            if status not in EFFECT_STATES:raise ValueError('Explicit reviewed effectiveness class required')
            if status=='not_classified':
                if not pd.isna(span):raise ValueError('Unclassified effectiveness cannot contain a positive evidence claim')
            elif not isinstance(span,str)or not span or ' '.join(span.split())not in' '.join(evidence.split()):
                raise ValueError('Exact reviewed effectiveness evidence required')
        approved=_date_pair(row.authorization_date,row.authorization_date_text,evidence)
        _date_pair(row.effective_date,row.effective_date_text,evidence)
        document=docs.loc[(link.event_id,link.version_id)]
        published=_utc([document.published_at],'publication')[0].tz_convert('America/New_York').date()
        if approved is not None and approved>published:raise ValueError('A reported authorization cannot have a future approval date')
        if row.authorization_state=='current_authorization_disclosure'and not(re.search(r'\b(?:authoriz\w*|approv\w*|increas\w*|replenish\w*)\b',evidence,re.I)and re.search(r'\brepurchas\w*\b|\bbuy[ -]?back\b',evidence,re.I)):
            raise ValueError('Explicit authorization and repurchase evidence required')
    lookup=table.set_index('link_id');output=[]
    for row in result.to_dict('records'):
        row.update(repurchase_terms_known=False,authorization_state=None,program_change=None,instrument_scope=None,
            authorization_date=None,effective_date=None,is_current_authorization_disclosure=None,
            completion_status='not_certified',terms_available_at=pd.NaT)
        if enriched:row.update(effectiveness_status=None,effectiveness_evidence=None)
        key=row['link_id']
        if row['event_association_admitted']and key in lookup.index:
            item=lookup.loc[key]
            if item.terms_known_at<=cutoff:
                row.update(repurchase_terms_known=True,authorization_state=item.authorization_state,
                    program_change=item.program_change,instrument_scope=item.instrument_scope,
                    authorization_date=None if pd.isna(item.authorization_date)else item.authorization_date,
                    effective_date=None if pd.isna(item.effective_date)else item.effective_date,
                    is_current_authorization_disclosure=(item.authorization_state=='current_authorization_disclosure')if item.authorization_state!='unresolved'else None,
                    terms_available_at=item.terms_known_at)
                if enriched:
                    row.update(effectiveness_status=item.effectiveness_status,
                        effectiveness_evidence=None if pd.isna(item.effectiveness_evidence)else item.effectiveness_evidence)
        output.append(row)
    extra=['repurchase_terms_known','authorization_state','program_change','instrument_scope','authorization_date',
        'effective_date','is_current_authorization_disclosure','completion_status','terms_available_at']
    if enriched:extra.extend(EFFECT_FIELDS)
    output=pd.DataFrame(output,columns=[*result.columns,*extra])
    output.attrs.update(result.attrs,repurchase_input_only=True,completed_repurchases_certified=False,
        security_class_purchase_certified=False,coverage_complete=False,sentiment_assigned=False)
    return output
