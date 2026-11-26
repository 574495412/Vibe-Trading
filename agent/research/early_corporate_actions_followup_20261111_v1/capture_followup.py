"""Fetch observed primary links for the next native held-event preflight."""
import requests
from bs4 import BeautifulSoup
from common import HERE, read, save, sha

def main():
    folder=HERE/'runtime/sources_v2';receipts=read(folder/'receipts.json')
    links=[]
    for row in receipts:
        for link in row.get('links',[]):
            if row['name'].startswith('ALB_list'):
                links.append(('ALB','https://www.prnewswire.com'+link['url'],link['text']))
            elif row['name']=='NUE_index':
                url=link['url'] if link['url'].startswith('http') else 'https://investors.nucor.com'+link['url']
                links.append(('NUE',url,link['text']))
    assert len(links) in {4,5}
    expanded=[]
    for symbol,url,title in links:
        key=(url.rsplit('/',1)[-1].replace('.html','') if symbol=='ALB' else 'NUE_194th')
        path=folder/(key+'.html');assert not path.exists()
        response=requests.get(url,timeout=25,headers={'User-Agent':'Vibe-Trading-public-research/0.1'})
        path.write_bytes(response.content)
        row={'symbol':symbol,'url':url,'path':str(path),'sha256':sha(path),'status':response.status_code,'listing_title_clock':title}
        if response.status_code==200:
            soup=BeautifulSoup(response.content,'html.parser');body=soup.select_one('.release-body') or soup.select_one('.module-news-details') or soup
            for tag in body(['script','style','nav','footer']):tag.decompose()
            row['text']=body.get_text(' ',strip=True)
        expanded.append(row);save(folder/'releases.json',expanded)
        print('PRIMARY_FOLLOWUP',symbol,response.status_code,title[:45],flush=True)

if __name__=='__main__':main()
