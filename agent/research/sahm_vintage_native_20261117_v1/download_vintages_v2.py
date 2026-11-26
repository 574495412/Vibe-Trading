"""Submit the observed public archive form once for the frozen 42 vintages."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import urllib.request
import urllib.parse

HERE=Path(__file__).resolve().parent


def main():
    plan=json.loads((HERE/'download_plan.json').read_text())
    assert not (HERE/'download_request_plan_v2.json').exists()
    payload={
        'form[units]':'lin',
        'form[obs_start_date]':plan['observation_range'][0],
        'form[obs_end_date]':plan['observation_range'][1],
        'form[entered_vintage_dates]':plan['vintage_dates'],
        'form[file_type]':'2',
        'form[file_format]':'csv',
        'form[download_data]':'',
    }
    assert len(plan['vintage_dates'].split())==42 and len(plan['vintage_dates'])<=500
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    (HERE/'download_request_plan_v2.json').write_text(json.dumps(dict(
        url=plan['form_url'],method='POST',payload=payload,retries=0,
        at=datetime.now(timezone.utc).isoformat(),max_bytes=8*2**20,
        protocol_sha256=sha(HERE/'protocol_v2.json'),form_sha256=sha(HERE/'references/alfred_form.html'),
        before_any_Sahm_states_accounts=True),indent=2)+'\n')
    receipt=dict(url=plan['form_url'],retries=0)
    try:
        request=urllib.request.Request(plan['form_url'],data=urllib.parse.urlencode(payload).encode())
        with urllib.request.urlopen(request,timeout=40) as response:
            body=response.read(8*2**20+1)
            assert len(body)<=8*2**20
            target=HERE/'runtime/sahm_vintages_v2.response'
            target.write_bytes(body)
            receipt.update(status=response.status,final_url=response.url,headers=dict(response.headers),
                bytes=len(body),sha256=sha(target),path=str(target),zip_signature=body.startswith(b'PK'))
    except Exception as exc:
        receipt['error']=repr(exc)
        raise
    finally:
        receipt['at']=datetime.now(timezone.utc).isoformat()
        (HERE/'download_receipt_v2.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print('DOWNLOADED',receipt.get('bytes'),receipt.get('zip_signature'))


if __name__=='__main__':main()
