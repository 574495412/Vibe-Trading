"""One public author classification definition request; not market data."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,io,json,urllib.request,zipfile
from capture_source import HERE

def main():
    assert not(HERE/'classification_receipt.json').exists()
    url='https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Siccodes48.zip'
    row=dict(url=url,captured_at=datetime.now(timezone.utc).isoformat(),requests=1,retries=0)
    try:
        with urllib.request.urlopen(url,timeout=40)as response:body=response.read();row['status']=response.status
    except Exception as error:
        row['error']=repr(error);(HERE/'classification_receipt.json').write_text(json.dumps(row,indent=2)+'\n');raise
    target=HERE/'references/Siccodes48.zip';target.write_bytes(body)
    row.update(path=str(target),sha256=hashlib.sha256(body).hexdigest(),bytes=len(body))
    with zipfile.ZipFile(io.BytesIO(body))as archive:
        assert len(archive.namelist())==1
        name=archive.namelist()[0];text=archive.read(name)
        assert Path(name).name==name and len(text)<200000
        (HERE/'references'/name).write_bytes(text)
        row['text_path']=str(HERE/'references'/name);row['text_sha256']=hashlib.sha256(text).hexdigest()
    (HERE/'classification_receipt.json').write_text(json.dumps(row,indent=2)+'\n')
    print('AUTHOR_CLASSIFICATION_CAPTURED',len(body),flush=True)

if __name__=='__main__':main()
