"""Native source ingestion without importing or executing the source package."""
import json, os
from common import HERE, read, save, sha


def main():
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    corpus = HERE / 'references/native_parts'
    corpus.mkdir(exist_ok=False)
    receipts, parts = [], []
    for row in read(HERE / 'source_receipts.json'):
        from pathlib import Path
        source = Path(row['path'])
        assert row['status'] == 200 and sha(source) == row['sha256']
        text = source.read_text()
        chunks = [text[i:i+12000] for i in range(0, len(text), 12000)]
        assert ''.join(chunks) == text
        for i, chunk in enumerate(chunks):
            file = corpus / f'{source.name}.{i+1}.txt'
            file.write_text(chunk)
            result = json.loads(DocReaderTool().execute(file_path=str(file)))
            assert result['status'] == 'ok' and not result['truncated']
            receipts.append(dict(source=str(source), part=i+1, result=result))
            parts.append(dict(path=str(file), sha256=sha(file), source_sha256=sha(source),
                              char_start=i*12000, char_end=i*12000+len(chunk)))
    save(HERE / 'native_document_readback.json', receipts)
    save(HERE / 'source_metadata.json', dict(parts=parts,
         native_DocReader_calls=len(receipts), source_files=4,
         source_reference_only_no_source_engine_imports_or_execution=True,
         fixed_source_bytes_pre2023_certified=False,
         paper_metadata_url='https://ink.library.smu.edu.sg/sis_research/2265/',
         paper_publication='April2011,author institutional metadata',
         paper_fulltext_read=False,
         discovery_limits=['GitHub history API403,not retried',
                           'SMU fulltext403,not retried;author download unavailable',
                           'CORN-U/K paper results and universality proof not reproduced']))
    print('NATIVE_CORN_SOURCE_INGESTED', len(receipts), flush=True)


if __name__ == '__main__':
    main()
