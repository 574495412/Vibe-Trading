"""Pin native owners and explicit input metadata before querying the new batch."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(name,x): (HERE/name).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')


def main():
    assert not (HERE/'implementation_freeze.json').exists()
    reviews = read(HERE/'reviews.json')
    for suffix in ['actual_review','counterfactual']:
        rows = []
        links = read(HERE/f'relations_{suffix}.json')
        for r in reviews:
            if not r['episode_id']: continue
            link = next(x for x in links if x['event_id']==r['event_id'])
            rows.append(dict(link_id=link['link_id'],event_id=link['event_id'],version_id=link['version_id'],
                symbol=link['symbol'],issuer_id=link['issuer_id'],episode_id=r['episode_id'],
                event_role=r['event_role'],role_evidence=r['relation_evidence'],
                qualification_evidence=r['qualification_evidence'],assignment_known_at=link['known_at']))
        assert len(rows)==17
        save(f'episode_assignments_{suffix}.json',rows)
    calendar_path=HERE.parent/'us_gpr_vintage_native_20261113_v1/runtime/inputs_recent/prepared.json'
    calendar=read(calendar_path)['markets']['US']['calendars']['monthly']
    selected=[(d,e)for d,e in zip(calendar['decisions'],calendar['executions'],strict=True)
              if '2025-07-01'<=d<='2025-09-30']
    assert selected==[('2025-07-31','2025-08-01'),('2025-08-29','2025-09-02'),('2025-09-30','2025-10-01')]
    save('original_decision_calendar.json',dict(source_path=str(calendar_path),source_sha256=sha(calendar_path),
        decisions=[d for d,_ in selected],executions=[e for _,e in selected],scope='Three original quarterly decision inputs,not funded accounts'))
    prior=HERE.parent/'policy_semantic_2023q3_native_20261113_v1'
    for p,h in read(prior/'evidence_manifest.json')['files'].items(): assert sha(p)==h,p
    tests=read(prior/'test_receipt.json')
    tests.update(original_log_path=str(prior/'tests.log'),reused_not_new_tests=True,
                 original_receipt_path=str(prior/'test_receipt.json'),original_receipt_sha256=sha(prior/'test_receipt.json'))
    save('test_receipt_reused.json',tests)
    paths=[ROOT/p for p in [
        'agent/backtest/loaders/issuer_event_news.py','agent/backtest/loaders/issuer_event_episodes.py',
        'agent/backtest/loaders/issuer_policy_news.py','agent/backtest/loaders/source_archive.py',
        'agent/backtest/loaders/historical_events.py','agent/tests/test_issuer_event_news.py',
        'agent/tests/test_issuer_policy_news.py','agent/tests/test_issuer_event_episodes.py',
        'agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
    paths+=list(HERE.glob('*.py'))
    paths+=[HERE/name for name in ['documents.json','relations_actual_review.json','relations_counterfactual.json',
        'reviews.json','annotation_summary.json','episode_assignments_actual_review.json','episode_assignments_counterfactual.json',
        'original_decision_calendar.json','test_receipt_reused.json','manual_review_progress.json','reading_coverage_notes.json','quarter_expected_source_counts.json']]
    paths+=[calendar_path,prior/'evidence_manifest.json',prior/'test_receipt.json',prior/'tests.log']
    hashes={str(p):sha(p)for p in paths}
    save('implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        scope='Native owner and new source metadata freeze before input queries;no factor/account run',owner_hashes=hashes))
    for p in paths:
        destination=HERE/'owner_sources'/p.relative_to(ROOT)
        destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,destination)
        assert sha(destination)==hashes[str(p)]
    print('FROZEN_NATIVE_OWNERS',len(hashes),'new_tests',0,'prior_tests_reused',45,flush=True)


if __name__=='__main__': main()
