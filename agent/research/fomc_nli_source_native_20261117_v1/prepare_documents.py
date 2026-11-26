"""Verify original bytes through the unchanged native text parser."""
from pathlib import Path
import pandas as pd
from common import HERE, read, save, sha
from backtest.loaders.fomc_text import statement_text


def main():
    assert read(HERE/'semantic_preflight.json')['passed']
    assert not (HERE/'runtime/documents.json').exists()
    for path,digest in read(HERE/'protocol.json')['inputs'].items(): assert sha(path)==digest,path
    docs=[]
    for row in pd.read_csv(read(HERE/'protocol.json')['source_inputs']['statement_events']).to_dict('records'):
        assert sha(row['source_path'])==row['content_sha256']
        parsed=statement_text(Path(row['source_path']).read_bytes(),source_sha256=row['content_sha256'],published_at=row['published_at'])
        assert parsed['text']==row['text'] and parsed['text_sha256']==row['text_sha256']
        # The inherited table also contains unrelated missing novelty metrics;
        # those NaNs are not model inputs and must not enter strict JSON.
        source={k:row[k] for k in ['event_id','source_path','content_sha256','source_url','published_at','available_at']}
        docs.append({**source,**parsed})
    assert len(docs)==38
    save(HERE/'runtime/documents.json',docs)
    print('ORIGINAL_DOCUMENTS',len(docs),flush=True)


if __name__=='__main__': main()
