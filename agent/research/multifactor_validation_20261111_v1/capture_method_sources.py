"""Capture primary methodology and official HK publication guidance."""
import urllib.request
from common import HERE,save,sha


def main():
    out=HERE/'runtime/method_sources_v1';out.mkdir(parents=True,exist_ok=False)
    jobs=[('circular_blocks.html','https://bashtage.github.io/arch/bootstrap/generated/arch.bootstrap.CircularBlockBootstrap.html'),
          ('confidence_intervals.html','https://bashtage.github.io/arch/bootstrap/confidence-intervals.html'),
          ('hkex_faq.html','https://www.hkex.com.hk/Global/Exchange/FAQ/Getting-Started?sc_lang=en')]
    rows=[]
    for name,url in jobs:
        row={'url':url}
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Vibe-Trading-public-research'}),timeout=25) as r:
                path=out/name;path.write_bytes(r.read());row.update(status=r.status,path=str(path),sha256=sha(path))
        except Exception as exc:row.update(status='fetch_failed',error_type=type(exc).__name__)
        rows.append(row)
    save(out/'manifest.json',{'sources':rows,'implementation':'Independent local NumPy paired circular-block implementation, not copied arch source','source_version_seen':'arch documentation8.0.0'})
    print([(x['url'],x['status']) for x in rows],flush=True)


if __name__=='__main__':main()
