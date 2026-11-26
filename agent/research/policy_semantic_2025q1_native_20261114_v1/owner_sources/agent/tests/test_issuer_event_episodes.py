import hashlib

import pandas as pd
import pytest

from backtest.loaders.issuer_event_episodes import latest_issuer_episode_disclosures_at,ASSIGNMENT_FIELDS

BODY=b'<html><h1>ACME CORPORATION</h1><p>Restriction pending.</p><p>Court lifted restriction.</p><p>Other approvals remain pending.</p></html>'
SHA=hashlib.sha256(BODY).hexdigest()


def doc(event='old',version='v1',available='2023-06-01T21:00:00Z'):
    return dict(event_id=event,version_id=version,symbol='ACME.US',issuer_id='cik:1',
        published_at=available,available_at=available,source_url='https://example.org/'+event+'.htm',content_sha256=SHA)


def link(event='old',key='old-link',known='2023-06-01T21:00:00Z',evidence='Restriction pending.'):
    return dict(link_id=key,event_id=event,version_id='v1',symbol='ACME.US',issuer_id='cik:1',known_at=known,
        relation='direct_policy_subject',identity_evidence='ACME CORPORATION',relation_evidence=evidence,
        review_method='Explicit source review,not operative certification')


def assignment(event='old',key='old-link',known='2023-06-01T21:00:00Z',role='pending',evidence='Restriction pending.'):
    return dict(link_id=key,event_id=event,version_id='v1',symbol='ACME.US',issuer_id='cik:1',episode_id='case',
        event_role=role,role_evidence=evidence,qualification_evidence='Other approvals remain pending.',assignment_known_at=known)


def read(d=None,l=None,a=None,clock='2023-07-15T20:00:00Z'):
    return latest_issuer_episode_disclosures_at(pd.DataFrame(d or [doc()]),pd.DataFrame(l or [link()]),{SHA:BODY},
        pd.DataFrame([assignment()]if a is None else a,columns=ASSIGNMENT_FIELDS),symbol='ACME.US',as_of=clock)


def test_source_clock_beats_later_retrospective_annotation_clock_without_mutation():
    d=[doc(available='2023-06-20T21:00:00Z'),doc('new',available='2023-07-01T21:00:00Z')]
    l=[link(known='2023-09-10T00:00:00Z'),link('new','new-link','2023-08-01T00:00:00Z','Court lifted restriction.')]
    a=[assignment(known='2023-09-10T00:00:00Z'),assignment('new','new-link','2023-08-01T00:00:00Z','lifted','Court lifted restriction.')]
    original=[dict(x)for x in a];out=read(d,l,a,clock='2023-09-15T20:00:00Z')
    assert out.latest_event_id.tolist()==['new'] and out.latest_event_role.tolist()==['lifted']
    assert out.known_history_event_ids.tolist()==[['old','new']] and a==original
    assert not out.attrs['operative_status_certified'] and not out.attrs['coverage_complete']


def test_new_disclosure_joins_only_when_source_annotation_and_assignment_are_known():
    d=[doc(),doc('new',available='2023-07-01T21:00:00Z')]
    l=[link(),link('new','new-link','2023-07-03T21:00:00Z','Court lifted restriction.')]
    a=[assignment(),assignment('new','new-link','2023-07-04T21:00:00Z','lifted','Court lifted restriction.')]
    assert read(d,l,a,clock='2023-07-02T21:00:00Z').latest_event_id.tolist()==['old']
    assert read(d,l,a,clock='2023-07-03T21:00:00Z').attrs['admitted_relations_without_known_assignment']==1
    assert read(d,l,a,clock='2023-07-04T21:00:00Z').latest_event_id.tolist()==['new']


def test_later_unreviewed_company_document_reported_without_inferred_resolution():
    out=read(d=[doc(),doc('unreviewed',available='2023-07-01T21:00:00Z')])
    assert out.latest_event_id.tolist()==['old']
    assert out.later_unassigned_company_source_count.tolist()==[1]
    assert not out.attrs['operative_status_certified']


def test_unreviewed_revision_invalidates_previous_annotation():
    out=read(d=[doc(),doc('old','v2','2023-07-01T21:00:00Z')])
    assert out.empty and out.attrs['selected_source_rows']==1
    assert not out.attrs['no_news_absence_inferred']


def test_tied_source_clocks_retain_all_candidates_without_arbitrary_winner():
    d=[doc(),doc('second')];l=[link(),link('second','second-link',evidence='Court lifted restriction.')]
    a=[assignment(),assignment('second','second-link',role='lifted',evidence='Court lifted restriction.')]
    row=read(d,l,a).iloc[0]
    assert row.ambiguous_latest_source_clock and row.latest_event_id is None and row.latest_event_role is None
    assert {r['event_id']for r in row.latest_disclosures}=={'old','second'}


def test_future_source_and_assignment_do_not_change_historical_prefix():
    d=[doc(),doc('future',available='2023-08-01T21:00:00Z')]
    l=[link(),link('future','future-link','2023-08-01T21:00:00Z')]
    a=[assignment(),assignment('future','future-link','2023-08-01T21:00:00Z')]
    pd.testing.assert_frame_equal(read(d,l,a),read(),check_exact=True)


def test_missing_episode_assignment_stays_unknown_not_zero_news():
    out=read(a=[]);assert out.empty
    assert out.attrs['admitted_relations_without_known_assignment']==1 and out.attrs['unassigned_event_ids']==['old']


@pytest.mark.parametrize('change',[
    {'issuer_id':'other'}, {'link_id':'missing'}, {'assignment_known_at':'2023-06-01T20:00:00Z'},
    {'assignment_known_at':'2023-07-01'}, {'role_evidence':'A sector-wide ban.'},
    {'qualification_evidence':'All approvals received.'},
])
def test_conflicting_identity_clock_and_evidence_rejected(change):
    a=assignment();a.update(change)
    with pytest.raises(ValueError):read(a=[a])


def test_conflicting_assignment_versions_reject_but_identical_duplicates_do_not_multiply():
    a=assignment();other=dict(a,event_role='lifted')
    with pytest.raises(ValueError,match='Conflicting'):read(a=[a,other])
    pd.testing.assert_frame_equal(read(a=[a,a]),read(),check_exact=True)


def test_nonadmitted_relationship_cannot_be_promoted_by_episode_metadata():
    l=link();l['relation']='mention_only'
    with pytest.raises(ValueError,match='admitted'):read(l=[l])
