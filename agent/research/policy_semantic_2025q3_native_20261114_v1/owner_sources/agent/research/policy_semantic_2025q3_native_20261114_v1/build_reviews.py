"""Explicit source-only retrospective decisions; no automatic polarity."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re

HERE = Path(__file__).resolve().parent


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name, x): (HERE/name).write_text(json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
def d(role, relation, episode, identity, evidence=None, qualification=None, note=''):
    return dict(role=role, relation=relation, episode=episode, identity=identity,
                evidence=evidence, qualification=qualification, note=note)


MANUAL = read(HERE/'manual_review_progress.json')
assert len(MANUAL)==31
DECISIONS = {q['accession']:MANUAL[str(i)] for i,q in enumerate(read(HERE/'review_queue.json'))}


def match(pattern, text, unique=True):
    matches = list(re.finditer(pattern, text, re.I))
    assert matches and (len(matches) == 1 or not unique), (pattern, len(matches))
    return matches[0].group()


def main():
    assert not (HERE/'reviews.json').exists()
    for p, h in read(HERE/'preparation_manifest.json')['files'].items(): assert sha(p) == h, p
    for p, h in read(HERE/'input_dependencies.json').items(): assert sha(p) == h, p
    queue = read(HERE/'review_queue.json')
    assert {q['accession'] for q in queue} == set(DECISIONS)
    docs = {(x['issuer_id'], x['accession'], x['symbol']): x for x in read(HERE/'documents.json')}
    actual, scenario, reviews = [], [], []
    clock = datetime.now(timezone.utc).isoformat()
    for q in queue:
        x = DECISIONS[q['accession']]
        text = read(Path(q['directory'])/'admission.json')['visible_text']
        doc = docs[('cik:'+q['cik'], q['accession'], q['symbols'][0])]
        identity = match(x['identity'], text, unique=False)
        evidence = match(x['evidence'], text) if x['evidence'] else q['hits'][0]['context']
        qualification = match(x['qualification'], text) if x['qualification'] else None
        reviews.append(dict(event_id=doc['event_id'], accession=q['accession'], symbol=doc['symbol'],
            issuer_id=doc['issuer_id'], version_id=doc['version_id'], content_sha256=doc['content_sha256'],
            source_directory=q['directory'], event_role=x['role'], relation=x['relation'], episode_id=x['episode'],
            identity_evidence=identity, relation_evidence=evidence, qualification_evidence=qualification,
            review_notes=x['note'], actual_reviewed_at=clock, model_availability_assumption=doc['available_at'],
            historical_semantic_processing_certified=False, polarity=None, score=None))
        base = dict(link_id=doc['event_id']+'__review', event_id=doc['event_id'], version_id=doc['version_id'],
            symbol=doc['symbol'], issuer_id=doc['issuer_id'], relation=x['relation'], identity_evidence=identity,
            relation_evidence=evidence)
        actual.append(dict(**base, known_at=clock, review_method='Actual retrospective review at recorded UTC;not automated historical classification'))
        scenario.append(dict(**base, known_at=doc['available_at'], review_method='Retrospective counterfactual acceptance+1h processing;NOT observed historical annotation'))
    assert Counter(r['relation'] for r in reviews) == dict(direct_policy_subject=11, direct_business_subject=5, corporate_macro_outlook=1, mention_only=10, unknown=4)
    save('reviews.json', reviews); save('relations_actual_review.json', actual); save('relations_counterfactual.json', scenario)
    save('annotation_summary.json', dict(reviewed_sources=31, source_ready_records=297, source_unknown_records=18,
        nonhit_source_records_unreviewed=266, relation_counts=dict(Counter(r['relation'] for r in reviews)),
        unique_issuer_story_groups=len({r['episode_id'] for r in reviews if r['episode_id']}),
        no_polarity_or_scores=True, new_FA=0, new_accounts=0, new_benches=0))
    print('ANNOTATED', read(HERE/'annotation_summary.json'), flush=True)


if __name__ == '__main__': main()
