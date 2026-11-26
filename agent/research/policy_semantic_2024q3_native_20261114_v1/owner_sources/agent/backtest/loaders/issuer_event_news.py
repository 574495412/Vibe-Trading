"""Typed issuer-news relationships over the existing native source/clock reader.

Local input extension, not a semantic classifier or a trading signal. Explicit
reviewed business news, geopolitical subjects and corporate macro forecasts
must not become assertions that a government implemented a policy action.
"""
import pandas as pd

from backtest.loaders.issuer_policy_news import (
    RELATIONS, RELATION_FIELDS, issuer_policy_news_at,
)


EVENT_RELATIONS = RELATIONS | {
    'direct_geopolitical_subject', 'direct_business_subject',
    'corporate_macro_outlook',
}
EVENT_DOMAINS = {
    'direct_policy_subject': 'policy_relationship',
    'named_affected_product': 'policy_relationship',
    'direct_geopolitical_subject': 'geopolitical_relationship',
    'direct_business_subject': 'business_disclosure',
    'corporate_macro_outlook': 'corporate_forecast_not_policy_actual',
}


def issuer_event_news_at(documents, relations, source_bodies, *, symbol,
                         as_of, lookback_days=30):
    """Read exact typed document/annotation versions at an explicit cutoff.

    Native policy reader owns validation of source bytes, company binding,
    exact evidence, revision selection and both availability clocks. New
    types are passed as unresolved to that validator, then restored on its
    exact selected annotation IDs. They never change the policy reader's
    allowed types or global state. Admission means a reviewed relationship;
    corporate forecasts are not government actuals, and no trading direction,
    surprise, impact magnitude or complete-news absence is inferred.
    """
    if not isinstance(relations, pd.DataFrame) or not set(RELATION_FIELDS)<=set(relations):
        raise ValueError('Explicit typed relation contract required')
    links=relations.loc[:,RELATION_FIELDS].drop_duplicates().copy()
    if not links.relation.isin(EVENT_RELATIONS).all():
        raise ValueError('Unsupported typed event relationship')
    # Mapping two different types to unknown must not conceal a conflict that
    # the owning validator would otherwise reject after drop_duplicates().
    if (links.link_id.duplicated().any()
            or links.duplicated(['event_id','version_id','known_at']).any()):
        raise ValueError('Conflicting typed annotation versions')
    types=dict(zip(links.link_id,links.relation,strict=True))
    mapped=links.copy()
    mapped.loc[~mapped.relation.isin(RELATIONS),'relation']='unknown'
    output=issuer_policy_news_at(documents,mapped,source_bodies,
                                symbol=symbol,as_of=as_of,lookback_days=lookback_days).copy()
    if len(output):
        known=output.link_id.notna()
        output.loc[known,'relation']=output.loc[known,'link_id'].map(types)
        output['event_domain']=output.relation.map(EVENT_DOMAINS)
        output['event_association_admitted']=output.relation.isin(EVENT_DOMAINS)
        output['reason']=output.reason.where(~output.event_association_admitted,'source_explicit_typed_review')
    else:
        output['event_domain']=pd.Series(dtype=object)
        output['event_association_admitted']=pd.Series(dtype=bool)
    output=output.drop(columns=['association_admitted'])
    output.attrs.update(coverage_complete=False,sentiment_assigned=False,
                        historical_first_seen_certified=False,
                        semantic_inference_certified=False,typed_issuer_event_input=True,
                        corporate_forecasts_are_policy_actuals=False)
    return output
