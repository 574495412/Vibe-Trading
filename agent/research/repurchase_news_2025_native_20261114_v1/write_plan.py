from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def write(name,rows):
 p=HERE/name;assert not p.exists();p.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
def row(i,start,end,change='unspecified',scope='common_equity',date=None,date_text=None,state='current_authorization_disclosure',note='',**kw):
 return dict(i=i,start=start,end=end,change=change,scope=scope,date=date,date_text=date_text,state=state,note=note,**kw)
