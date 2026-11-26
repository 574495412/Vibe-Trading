"""Pin/read source arithmetic and disclose inconsistent source descriptions."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import urllib.request

import pandas as pd

from common import HERE, read, save, sha


def main():
    assert not (HERE/'source_receipts.json').exists()
    commit='9f053398c4995651d822e90d81526d0644c6f3e5'
    old=HERE.parent/'size_price_source_native_20261116_v1/references'
    tree=read(old/'github_tree.json');assert not tree.get('truncated')
    blobs={r['path']:r['sha']for r in tree['tree']}
    paths=['Signals/pyCode/Predictors/ZZ2_AnnouncementReturn.py',
        'Signals/LegacyStataCode/Predictors/ZZ2_AnnouncementReturn.do']
    save(HERE/'source_capture_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),
        fixed_commit=commit,paths=paths,retries=0,max_bytes_each=65536,
        first_discovery_wrong_nonZZ2_URL_HTTP404=True,
        corrected_path_from_fixed_cached_Git_tree=True,before_new_features_outcomes=True))
    receipts=[]
    for relative in paths:
        url=f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{commit}/{relative}'
        try:
            with urllib.request.urlopen(url,timeout=40)as response:
                body=response.read(65537);assert len(body)<=65536
                blob=hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest()
                assert blob==blobs[relative]
                target=HERE/'references'/Path(relative).name;target.write_bytes(body)
                receipts.append(dict(url=url,status=response.status,path=str(target),sha256=sha(target),
                    git_blob_sha=blob,expected_git_blob_sha=blobs[relative],retries=0))
        except Exception as exc:
            receipts.append(dict(url=url,error=repr(exc),retries=0));save(HERE/'source_receipts.json',receipts);raise
    for name in ['SignalDoc.csv','LICENSE','github_tree.json']:
        target=HERE/'references'/name;target.write_bytes((old/name).read_bytes())
        receipts.append(dict(path=str(target),sha256=sha(target),reused_from=str(old/name),new_HTTP=False))
    save(HERE/'source_receipts.json',receipts)
    doc=pd.read_csv(HERE/'references/SignalDoc.csv');row=doc.loc[doc.Acronym.eq('AnnouncementReturn')]
    assert len(row)==1 and row.iloc[0]['Sign']==1 and row.iloc[0]['Portfolio Period']==1
    save(HERE/'source_conflicts.json',dict(
        primary='Exact pinned Python arithmetic; legacy Stata independently agrees on fourreturn[-2,+1] and marketRFplus',
        Python_aboutme='Calls three-day window; executed source uses four daily return rows',
        SignalDoc_window='one day before to two days after[-1,+2]; differs from executed[-2,+1]',
        SignalDoc_market='ret-mktrf+rf in prose; executed Python/Stata ret-(mktrf+rf)',
        source_6month_carry='Source Python only fills within persecurity observed event-month min/max; local causal6calendar-month carry excludes future tail eligibility',
        local_source_event='SEC8K2.02acceptance date,not CompustatRDQ or certified initialearningsdate',
        no_external_code_import_or_execution=True,full_original_paper_read=False,
        hypotheses_or_financial_results_not_yet_computed=True))
    texts=[('Python', (HERE/'references'/Path(paths[0]).name).read_text()),
        ('Stata',(HERE/'references'/Path(paths[1]).name).read_text()),
        ('SignalDoc_AnnouncementReturn',row.to_csv(index=False)),
        ('LICENSE',(HERE/'references/LICENSE').read_text())]
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
    from src.config.accessor import reset_env_config
    from src.tools.doc_reader_tool import DocReaderTool
    reset_env_config();readback=[]
    for name,text in texts:
        for i in range(0,len(text),10000):
            target=HERE/'references'/f'{name}_{i//10000}.txt';target.write_text(text[i:i+10000])
            result=json.loads(DocReaderTool().execute(file_path=str(target)))
            assert result['status']=='ok'and not result['truncated'];readback.append(result)
    save(HERE/'native_doc_readback.json',readback)
    print('CAPTURED',len(receipts),'source receipts;',len(readback),'native read_document calls')


if __name__=='__main__':main()
