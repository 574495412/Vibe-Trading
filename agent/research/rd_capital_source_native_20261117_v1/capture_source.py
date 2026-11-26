"""Read pinned RDcap math and its source portfolio convention, without execution."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,urllib.request
import pandas as pd
from common import HERE,read,save,sha


def main():
    assert not (HERE/'source_receipts.json').exists()
    old=HERE.parent/'size_price_source_native_20261116_v1/references'
    tree=read(old/'github_tree.json');assert not tree.get('truncated')
    expected={r['path']:r['sha']for r in tree['tree']}
    commit='9f053398c4995651d822e90d81526d0644c6f3e5'
    paths=['Signals/pyCode/Predictors/RDcap.py','Signals/LegacyStataCode/Predictors/RDcap.do']
    save(HERE/'source_capture_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),
        commit=commit,paths=paths,retries=0,max_bytes_each=65536,before_new_RDcap_inputs_or_FA=True))
    receipts=[]
    for relative in paths:
        url=f'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/{commit}/{relative}'
        try:
            with urllib.request.urlopen(url,timeout=40)as response:
                body=response.read(65537);assert len(body)<=65536
                blob=hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest()
                assert blob==expected[relative]
                target=HERE/'references'/Path(relative).name;target.write_bytes(body)
                receipts.append(dict(url=url,status=response.status,path=str(target),sha256=sha(target),
                    git_blob_sha=blob,expected_git_blob_sha=expected[relative],retries=0))
        except Exception as exc:
            receipts.append(dict(url=url,error=repr(exc),retries=0));save(HERE/'source_receipts.json',receipts);raise
    for name in ['SignalDoc.csv','LICENSE','github_tree.json']:
        target=HERE/'references'/name;target.write_bytes((old/name).read_bytes())
        receipts.append(dict(path=str(target),sha256=sha(target),reused_from=str(old/name),new_HTTP=False))
    save(HERE/'source_receipts.json',receipts)
    row=pd.read_csv(HERE/'references/SignalDoc.csv');row=row.loc[row.Acronym.eq('RDcap')]
    assert len(row)==1 and row.iloc[0]['Sign']==1 and row.iloc[0]['Portfolio Period']==12
    texts=[('RDcap_Python',(HERE/'references/RDcap.py').read_text()),('RDcap_Stata',(HERE/'references/RDcap.do').read_text()),
        ('SignalDoc_RDcap',row.to_csv(index=False)),('LICENSE',(HERE/'references/LICENSE').read_text())]
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
    from src.config.accessor import reset_env_config
    from src.tools.doc_reader_tool import DocReaderTool
    reset_env_config();docs=[]
    for name,text in texts:
        for start in range(0,len(text),10000):
            path=HERE/'references'/f'{name}_{start//10000}.txt';path.write_text(text[start:start+10000])
            result=json.loads(DocReaderTool().execute(file_path=str(path)))
            assert result['status']=='ok'and not result['truncated'];docs.append(result)
    save(HERE/'native_doc_readback.json',docs)
    save(HERE/'source_admission.json',dict(commit=commit,formula='(xrd+.8L12xrd+.6L24xrd+.4L36xrd+.2L48xrd)/at',sign=1,small_filter='lowest pandas qcut size tertile,whole source panel before R&D exclusions',source_holding_months=12,source_formation_month=6,source_portfolio='Value weighted half-tail portfolios per SignalDoc;not local monthlyTop10',source_missing_rd_zero=True,original_full_paper_read=False,external_source_code_executed=False,native_DocReader_calls=len(docs)))
    print('CAPTURED_RDcap',len(receipts),len(docs),flush=True)


if __name__=='__main__':main()
