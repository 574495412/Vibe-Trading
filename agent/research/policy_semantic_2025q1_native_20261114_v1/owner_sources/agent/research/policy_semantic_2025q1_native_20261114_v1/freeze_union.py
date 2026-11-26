"""Freeze a partial union and scalar source-clock expectations before queries."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import shutil

import exchange_calendars as xcals
import pandas as pd

from backtest.loaders.issuer_event_news import EVENT_DOMAINS

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,x):(HERE/n).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')


def main():
    assert not(HERE/'union_implementation_freeze.json').exists()
    protocol=read(HERE/'union_protocol.json')
    for p,h in protocol['input_hashes'].items():assert sha(p)==h,p
    documents=read(HERE/'union_documents.json');reviews=read(HERE/'union_review_index.json')
    links=read(HERE/'union_relations_counterfactual.json')
    cal=xcals.get_calendar('XNYS');counts=[]
    for day in protocol['native_query_original_decisions']:
        clock=cal.session_close(pd.Timestamp(day));selected={}
        for doc in documents:
            available=pd.Timestamp(doc['available_at'])
            if available>clock:continue
            old=selected.get(doc['event_id'])
            if old is None or available>pd.Timestamp(old['available_at']):selected[doc['event_id']]=doc
        admitted=[]
        for event,doc in selected.items():
            if pd.Timestamp(doc['available_at'])<clock-pd.Timedelta(days=90):continue
            eligible=[r for r in links if r['event_id']==event and r['version_id']==doc['version_id']
                      and pd.Timestamp(r['known_at'])<=clock]
            if not eligible:continue
            link=max(eligible,key=lambda r:pd.Timestamp(r['known_at']))
            if link['relation']in EVENT_DOMAINS:admitted.append(event)
        groups={reviews[event]['episode_id']for event in admitted}
        counts.append(dict(decision=day,known_document_relationships=len(admitted),issuer_story_groups=len(groups)))
    save('union_expected_source_counts.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        method='Independent scalar document/annotation metadata only;before native union input queries;no scores or returns',decisions=counts))
    for suffix in ['actual_review','counterfactual']:
        assignments=[]
        for link in read(HERE/f'union_relations_{suffix}.json'):
            r=reviews[link['event_id']]
            if link['relation']not in EVENT_DOMAINS:continue
            assert r['episode_id'] and r['relation_evidence']==link['relation_evidence']
            assignments.append(dict(link_id=link['link_id'],event_id=link['event_id'],version_id=link['version_id'],
                symbol=link['symbol'],issuer_id=link['issuer_id'],episode_id=r['episode_id'],
                event_role=r['event_role'],role_evidence=r['relation_evidence'],qualification_evidence=r.get('qualification_evidence'),
                assignment_known_at=link['known_at']))
        assert len(assignments)==125
        save(f'union_episode_assignments_{suffix}.json',assignments)
    paths=[Path(p)for p in read(HERE/'implementation_freeze.json')['owner_hashes']]
    paths+=list(HERE.glob('*.py'))
    paths+=[p for p in HERE.glob('union_*.json') if p.name!='union_implementation_freeze.json']
    hashes={str(p):sha(p)for p in paths}
    save('union_implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),owner_hashes=hashes))
    for p in paths:
        dest=HERE/'union_owner_sources'/p.relative_to(ROOT)
        dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
        assert sha(dest)==hashes[str(p)]
    print('UNION_INPUTS_FROZEN',len(hashes),counts,flush=True)


if __name__=='__main__':main()
