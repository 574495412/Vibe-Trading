"""Archive the exact HKEX full-market closure and clearing notices."""
from pathlib import Path
import re

import requests

from common import HERE, save, sha

NOTICES={
    '2023-09-01':'https://www.hkex.com.hk/News/Market-Communications/2023/2309012news?sc_lang=en',
    '2023-09-08':'https://www.hkex.com.hk/news/market-communications/2023/2309083news?sc_lang=en',
}


def main():
    out=HERE/'runtime/hk_closure_sources'
    out.mkdir()
    rows={}
    for date,url in NOTICES.items():
        response=requests.get(url,timeout=25)
        response.raise_for_status()
        source=out/(date+'.html')
        source.write_bytes(response.content)
        text=re.sub(r'\s+',' ',response.text)
        assert 'all trading sessions today (Friday)' in text and 'No securities clearing and settlement services will be provided for the day.' in text
        rows[date]=dict(date=date,url=url,path=str(source),sha256=sha(source),http=response.status_code,
                        trading_closed=True,clearing_and_settlement_closed=True)
    save(HERE/'hk_closures.json',rows)
    print('HKEX_CONFIRMED_CLOSURES',len(rows))


if __name__=='__main__':
    main()
