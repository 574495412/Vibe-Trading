"""Pin primary factor definitions and public French monthly inputs; never run external code."""
from datetime import datetime,timezone
import requests
from common import HERE,save,sha

def main():
    out=HERE/'runtime/sources_v1';out.mkdir(parents=True,exist_ok=False)
    commit='9f053398c4995651d822e90d81526d0644c6f3e5'
    urls={
        'reference.py.txt':f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{commit}/Signals/pyCode/Predictors/ZZ1_ResidualMomentum6m_ResidualMomentum.py',
        'reference.do.txt':f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{commit}/Signals/LegacyStataCode/Predictors/ZZ1_ResidualMomentum6m_ResidualMomentum.do',
        'LICENSE.txt':f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{commit}/LICENSE',
        'paper.pdf':'https://repub.eur.nl/pub/22252/ResidualMomentum-2011.pdf',
        'ff_monthly.zip':'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_CSV.zip',
        'ff_details.html':'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_factors.html',
        'ff_library.html':'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html',
    }
    receipts=[];session=requests.Session();session.headers['User-Agent']='Vibe-Trading public-source research/1.0'
    for name,url in urls.items():
        response=session.get(url,timeout=40);path=out/name;path.write_bytes(response.content)
        receipts.append(dict(name=name,url=url,status=response.status_code,path=str(path),sha256=sha(path),observed_at=datetime.now(timezone.utc).isoformat()))
        print(name,response.status_code,len(response.content),flush=True)
    save(HERE/'sources.json',dict(commit=commit,receipts=receipts,external_code_executed=False,source_code_copied_into_implementation=False))
    assert all(r['status']==200 for r in receipts)

if __name__=='__main__':main()
