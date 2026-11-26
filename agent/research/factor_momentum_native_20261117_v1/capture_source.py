"""Public AEA author working draft, without retrying denied publisher URLs."""
from datetime import datetime,timezone
import json,os,urllib.request
from common import HERE,read,save,sha


def main():
    assert not(HERE/'source_capture_plan.json').exists()
    url='https://www.aeaweb.org/conference/2020/preliminary/paper/RHhbnykd'
    save(HERE/'source_capture_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),
        url=url,retries=0,max_bytes=8*2**20,purpose='Read public2019Jun author conference draft;not2022publishercodepackage',
        no_denied_URL_retries=True,before_any_new_economic_inputs=True))
    with urllib.request.urlopen(url,timeout=40)as response:
        body=response.read(8*2**20+1);assert len(body)<=8*2**20 and body.startswith(b'%PDF')
        path=HERE/'references/AEA_2019Jun_factor_momentum.pdf';path.write_bytes(body)
        save(HERE/'source_receipt.json',dict(url=url,status=response.status,final_url=response.url,
            path=str(path),bytes=len(body),sha256=sha(path),at=datetime.now(timezone.utc).isoformat()))
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
    from src.config.accessor import reset_env_config
    from src.tools.doc_reader_tool import DocReaderTool
    reset_env_config();reads=[]
    for page in range(1,54):
        result=json.loads(DocReaderTool().execute(file_path=str(path),pages=str(page)))
        assert result['status']=='ok',result
        reads.append(result)
    save(HERE/'native_doc_readback.json',reads)
    print('AEA_SOURCE_AND_NATIVE_DOC_READS',len(body),len(reads),flush=True)


if __name__=='__main__':main()
