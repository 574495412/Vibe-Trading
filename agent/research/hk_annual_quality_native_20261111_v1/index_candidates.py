"""Unreviewed row locators; these are never admitted native fundamental inputs."""
from datetime import datetime, timezone
import re
import sys

from common import HERE, ROOT, read, save, sha


def main():
    out = HERE / 'runtime/candidate_index_v1'
    out.mkdir(parents=True, exist_ok=False)
    docs = read(HERE / 'capture_sources_v1.json')['documents']
    metadata = {r['news_id']: r for r in read(HERE/'protocol.json')['source_documents']}
    sys.path.insert(0, str(ROOT/'agent'))
    from src.tools.doc_reader_tool import DocReaderTool
    results = []
    for document in docs:
        assert sha(document['path']) == document['sha256']
        pages = read(document['text_path'])
        possible = {'profit': [], 'assets': []}
        for item in pages:
            lines = item['text'].splitlines()
            prefix = ' '.join(lines[:14])
            if re.search(r'(?:independent auditor|notes to|contents|reconciliation|sensitivity)', prefix, re.I):
                continue
            scope_profit = re.search(r'consolidated (?:income statement|statement(?:s)? of (?:profit|comprehensive income))', prefix, re.I)
            scope_assets = re.search(r'consolidated (?:balance sheet|statement(?:s)? of financial position)', prefix, re.I)
            if not (scope_profit or scope_assets):
                continue
            for index, line in enumerate(lines):
                if scope_profit and re.search(r'(?:^|\s)(?:profit for the year|profit after tax|net profit)\s+[\d(]', line, re.I):
                    possible['profit'].append(dict(page=item['page'], row=line.strip(),
                                                   headers=lines[:16], context=lines[max(0,index-1):index+4]))
                if scope_assets and re.match(r'^\s*total assets\s+[\d(]', line, re.I):
                    possible['assets'].append(dict(page=item['page'], row=line.strip(),
                                                   headers=lines[:18], context=lines[max(0,index-1):index+3]))
        # Only source-page reading receipts, not an automatic review decision.
        selected_pages = sorted({x['page'] for group in possible.values() for x in group})
        receipts = []
        for page in selected_pages:
            result = read_document = __import__('json').loads(DocReaderTool().execute(file_path=document['path'], pages=str(page)))
            assert result['status'] == 'ok' and not result['truncated']
            file = out / f"{document['news_id']}_p{page}.json"
            save(file, read_document)
            receipts.append(dict(page=page, path=str(file), sha256=sha(file)))
        row = dict(symbol=document['symbol'], news_id=document['news_id'],
                   collection_year=metadata[document['news_id']]['collection_year'],
                   title=metadata[document['news_id']]['title'], source_sha256=document['sha256'],
                   source_pdf=document['path'], candidates=possible, native_reading_receipts=receipts,
                   review_status='unreviewed', native_admitted=False)
        results.append(row)
        save(out/'index.json', results)
        print(row['symbol'], row['collection_year'], row['news_id'],
              {k:[(v['page'],v['row']) for v in values[:2]] for k,values in possible.items()}, flush=True)
    save(HERE/'candidate_index_summary.json', dict(
        captured_at=datetime.now(timezone.utc).isoformat(), documents=len(results),
        both_candidates=sum(bool(r['candidates']['profit']) and bool(r['candidates']['assets']) for r in results),
        native_page_receipts=sum(len(r['native_reading_receipts']) for r in results),
        index_path=str(out/'index.json'), index_sha256=sha(out/'index.json'),
        review_status='unreviewed_not_native_inputs', native_accounts=0))


if __name__ == '__main__':
    main()
