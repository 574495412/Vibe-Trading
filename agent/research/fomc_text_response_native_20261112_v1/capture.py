"""Bounded original Fed captures; no text score,selection or returns."""
from datetime import datetime,timezone
from pathlib import Path
from common import HERE,read,save,sha
from backtest.loaders._http import throttled_get


def main():
    plan=read(HERE/'capture_plan.json');assert not (HERE/'source_receipts.json').exists()
    urls=[('fed_method.html',plan['method_url'])]
    urls += [(p.rsplit('/',1)[-1],'https://www.federalreserve.gov'+p) for p in plan['additional_2022_statement_paths']]
    rows=[]
    for name,url in urls:
        r=None;row=dict(url=url,started_at=datetime.now(timezone.utc).isoformat());body=bytearray()
        try:
            r=throttled_get(url,host_key='fomc_text_source',min_interval=1.,timeout=30,stream=True)
            for chunk in r.iter_content(65536):
                if len(body)+len(chunk)>plan['max_bytes_per_source']:raise ValueError('Source exceeds bound')
                body.extend(chunk)
            path=HERE/'runtime/reference'/name;path.write_bytes(body)
            row.update(path=str(path),status=r.status_code,bytes=len(body),sha256=sha(path))
        except Exception as exc:row['error']=str(exc)
        finally:
            if r is not None:r.close()
        rows.append(row);save(HERE/'source_receipts.json',rows);print(name,row.get('status'),row.get('error',''),flush=True)


if __name__=='__main__':main()
