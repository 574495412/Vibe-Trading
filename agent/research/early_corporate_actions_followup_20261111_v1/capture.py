"""Capture identified company-authored MRO dividend releases, no source substitution."""
import requests
from bs4 import BeautifulSoup
from common import HERE, read, save, sha

def main():
    folder=HERE/'runtime/sources_v1'
    receipts=read(folder/'receipts.json')
    links={}
    for row in receipts:
        for link in row.get('links',[]):
            if not link['url'].endswith('.html') or '2020,' in link['text'] or '2023,' in link['text']:
                continue
            links[link['url']]=link['text']
    assert len(links)==8
    for relative,title in links.items():
        url='https://www.prnewswire.com'+relative
        path=folder/relative.rsplit('/',1)[-1]
        assert not path.exists()
        try:
            response=requests.get(url,timeout=25,headers={'User-Agent':'Vibe-Trading-public-research/0.1'})
            path.write_bytes(response.content)
            row={'name':path.stem,'url':url,'status':response.status_code,'path':str(path),'sha256':sha(path),'listing_title_clock':title}
            if response.status_code==200:
                soup=BeautifulSoup(response.content,'html.parser')
                article=soup.select_one('.release-body') or soup.select_one('article')
                row['body_text']=(article or soup).get_text(' ',strip=True)
                row['published_metadata']=[m.get('content') for m in soup.find_all('meta') if 'published' in str(m).lower()]
                text_path=path.with_suffix('.txt');text_path.write_text(row['body_text'])
                row.update(text_path=str(text_path),text_sha256=sha(text_path))
        except Exception as exc:
            row={'url':url,'error_type':type(exc).__name__}
        receipts.append(row);save(folder/'receipts_expanded.json',receipts)
        print('SOURCE',title[:45],row.get('status'),row.get('published_metadata'),flush=True)

if __name__=='__main__':main()
