"""Select the whole first source quarter, not issuers with attractive returns."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    assert not (HERE/'review_protocol.json').exists()
    queue=[r for r in read(HERE/'review_queue.json')if'2022-01-01'<=r['filing_date']<='2022-03-31']
    assert len(queue)==17
    save('review_protocol.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),scope='All17literal-candidate primary documents in2022Q1;no attachment request;full initial retrieval scope remains286documents',
        classes=['current_authorization_disclosure','historical_authorization_execution','unresolved'],
        fields=['issuer subject','common-equity authorization vs actual execution','reported authorization date or explicit unknown','new/incremental/replacement vs unclear','exact source quote and SHA'],
        exclusions='No inference of completed buybacks,quantity bought,cash distribution or government policy;cap amount never equals executed cash',
        amount_numeric_extraction=False,source_version_clock='Actual2026review;source+1h only explicitly counterfactual',
        inventory_sha256=sha(HERE/'review_queue.json'),documents=queue,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,goal_complete=False))
    # Preserve the whole source's candidate-context union for reading, not just
    # the first hit or an assumed first Item8 heading that could be a contents label.
    packets=[]
    for row in queue:
        text=read(row['admission_path'])['visible_text'];intervals=[]
        for hit in sorted(row['matches'],key=lambda x:x['context_start']):
            start,end=hit['context_start'],hit['context_end']
            if intervals and start<=intervals[-1][1]:intervals[-1][1]=max(end,intervals[-1][1])
            else:intervals.append([start,end])
        packets.append(dict(accession=row['accession'],symbols=row['symbols'],full_source_characters=len(text),
            intervals=[dict(start=s,end=e,text=text[s:e])for s,e in intervals],
            all_frozen_repurchase_candidate_contexts_covered=True))
    save('reading_packets.json',packets)
    print('FROZEN_REVIEW',len(queue),'characters',sum(sum(p['end']-p['start']for p in r['intervals'])for r in packets))
if __name__=='__main__':main()
