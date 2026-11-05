"""Local parsing of original filings. Run with bundled Python providing lxml."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib
import json
import re
from lxml import html
from ..broad_universe_source_audit_20261105_v1.link_covers import linked_securities

HERE=Path(__file__).resolve().parent


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):
    with Path(p).open('x') as f:json.dump(x,f,indent=2,sort_keys=True);f.write('\n')


def run():
    summary=read(HERE/'legal_capture_summary.json');folder=HERE/'legal_text';folder.mkdir(exist_ok=False);rows=[]
    for record in summary['results']:
        path=Path(record['file'])
        if sha(path)!=record['sha256']:raise ValueError('Original filing changed')
        if record['status']!='CAPTURED':continue
        root=html.fromstring(path.read_bytes())
        for node in root.xpath('//script|//style'):node.drop_tree()
        text=re.sub(r'\s+',' ',' '.join(root.itertext())).strip()
        text_path=folder/(record['key']+'.txt')
        with text_path.open('x') as f:f.write(text+'\n')
        headings=list(re.finditer(r'\bItem\s+(\d\.\d{2})\b',text,re.I));sections=[]
        for i,match in enumerate(headings):
            stop=headings[i+1].start() if i+1<len(headings) else len(text)
            sections.append({'item':match.group(1),'start':match.start(),'end':stop,'text':text[match.start():stop]})
        rows.append({'key':record['key'],'labels':record['labels'],'filing':record['filing'],
            'url':record['url'],'source_file':str(path),'source_sha256':record['sha256'],
            'text_file':str(text_path),'text_sha256':sha(text_path),'securities':linked_securities(path.read_bytes()),
            'sections':sections,'legal_event_semantics_automatically_verified':False})
    save(HERE/'legal_parsed.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),'filings':rows,
        'source_summary_sha256':sha(HERE/'legal_capture_summary.json'),'code_sha256':sha(Path(__file__)),
        'cover_parser_sha256':sha(HERE.parent/'broad_universe_source_audit_20261105_v1/link_covers.py'),'orders_enabled':False})
    print({'parsed_filings':len(rows),'source_failures':len(summary['results'])-len(rows)})


if __name__=='__main__':run()
