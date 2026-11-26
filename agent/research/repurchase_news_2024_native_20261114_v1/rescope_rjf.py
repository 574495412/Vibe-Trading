"""Additive source-evidence rescope;keep original frozen input/attempt intact."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
 assert not (HERE/'scoped_manual_reviews.json').exists()
 docs=read(HERE/'documents.json');links=read(HERE/'relations.json');terms=read(HERE/'terms.json');reviews=read(HERE/'manual_reviews.json')
 i=48;assert docs[i]['symbol']=='RJF.US';q=read(HERE/'protocol.json')['documents'][i];text=read(q['admission_path'])['visible_text']
 start='The Press Release also announced that the Board had authorized repurchase';end='applicable rules of the Exchange Act.';a=text.index(start);b=text.index(end,a)+len(end);evidence=text[a:b];clock=datetime.now(timezone.utc).isoformat()
 links[i]['known_at']=clock;links[i]['relation_evidence']=evidence;links[i]['review_method']+=';exact buyback sentence rescope at'+clock
 terms[i]['terms_known_at']=clock;terms[i]['terms_evidence']=evidence
 reviews[i].update(reviewed_at=clock,evidence=evidence,exact_review_span_start=a,exact_review_span_end=b,relation_evidence=evidence,relation_span_start=a,relation_span_end=b)
 reviews[i]['review_note']+=' Evidence start refined to unique buyback authorization sentence;unrelated preferred dividend prefix removed;classification/date/cap policy unchanged.'
 for n,v in [('scoped_relations.json',links),('scoped_terms.json',terms),('scoped_manual_reviews.json',reviews),('scoped_union_relations.json',read(HERE/'union_relations.json')[:117]+links),('scoped_union_terms.json',read(HERE/'union_terms.json')[:117]+terms)]:save(n,v)
 save('review_scope_correction.json',dict(detected_by='Scope check failed RJF.US before native success;dependent native validation had already been started by orchestrator and is retained as original broad-span technical attempt',reason='Generic Press Release also announced marker included unreviewed preferred-dividend prefix;buyback classification itself unchanged',original_inputs_preserved=True,original_implementation_freeze_sha256=sha(HERE/'implementation_freeze.json'),new_actual_review_at=clock,source_sha256=q['content_sha256'],corrected_start=start,corrected_end=end,source_span=[a,b],scoped_rows_changed=[48],changed_fields=['source evidence boundaries','actual review clocks','review description'],classification_dates_costs_window_unchanged=True,new_factor_calls=0,new_accounts=0,new_benches=0))
 print('RJF_RESCOPE',a,b,'original frozen ledgers retained')
if __name__=='__main__':main()
