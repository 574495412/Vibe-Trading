"""Capture pinned primary sources and actual native document-reader receipts.

This script fetches only the six frozen method/source documents. It never
imports or executes the R implementation, requests market data, or retries a
failed provider request. Native extraction and selected-page rendering are
recorded separately from the subsequent human-readable image inspection.
"""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import shutil
import subprocess

import requests
from pypdf import PdfReader

from common import HERE, read, save, sha


def now():
    return datetime.now(timezone.utc).isoformat()


def main():
    protocol_path = HERE / 'protocol.json'
    assert sha(protocol_path) == '290f54ca093b6e4a6a2c1f23d1b5468d80aa0aa6370fdd795f5b411d4bbace5a'
    protocol = read(protocol_path)
    assert len(protocol['source_files']) == 6
    reference_dir = HERE / 'references'
    reference_dir.mkdir(exist_ok=False)
    assert not (HERE / 'source_receipts.json').exists()
    receipts = []
    for name, source in protocol['source_files'].items():
        row = dict(name=name, url=source['url'], requested_at=now(), expected_sha256=source['sha256'])
        try:
            response = requests.get(source['url'], timeout=(10, 45),
                                    headers={'User-Agent': 'Mozilla/5.0 quantitative method-source audit'})
            row.update(status=int(response.status_code), final_url=response.url,
                       bytes=len(response.content), received_at=now(),
                       redirect_statuses=[int(r.status_code) for r in response.history],
                       actual_HTTP_GETs_including_redirects=1 + len(response.history),
                       headers={k: v for k, v in response.headers.items()
                                if k.lower() in ['content-type', 'last-modified', 'etag']})
            target = reference_dir / name
            target.write_bytes(response.content)
            row.update(path=str(target), sha256=sha(target))
            row['expected_sha256_matches'] = row['sha256'] == row['expected_sha256']
            receipts.append(row)
            save(HERE / 'source_receipts.json', receipts)
            assert response.status_code == 200, row
            assert row['expected_sha256_matches'], row
            if name.endswith('.pdf'):
                assert response.content.startswith(b'%PDF'), row
            print('PINNED_AR2_SOURCE', name, row['status'], row['bytes'], row['sha256'], flush=True)
        except Exception as exc:
            if row not in receipts:
                row['failure'] = repr(exc)
                receipts.append(row)
                save(HERE / 'source_receipts.json', receipts)
            raise
    paper = reference_dir / 'ar2017.pdf'
    assert len(PdfReader(paper).pages) == 61
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    reader = DocReaderTool()
    documents = []

    def record(path, *, page=None):
        arguments = dict(file_path=str(path))
        if page is not None:
            arguments['pages'] = str(page)
        record_row = dict(call_number=len(documents) + 1, requested_at=now(), arguments=arguments,
                          source_sha256=sha(path))
        if page is not None:
            record_row.update(pdf_page_1based=page, pdf_index_0based=page - 1)
        result = json.loads(reader.execute(**arguments))
        record_row.update(completed_at=now(), result=result)
        documents.append(record_row)
        save(HERE / 'native_document_readback.json', documents)
        print('NATIVE_AR2_DOCUMENT', record_row['call_number'], path.name, page,
              result.get('status'), result.get('char_count'), result.get('truncated'), flush=True)

    for name in protocol['source_files']:
        if name != 'ar2017.pdf':
            record(reference_dir / name)
    for page in range(1, 62):
        record(paper, page=page)
    assert len(documents) == 66
    # These are source-image renders for read-only verification, not edited PDFs.
    renderer = shutil.which('pdftoppm')
    renders = []
    if renderer:
        for page in [10, 11, 13, 14, 20, 21]:
            target = reference_dir / f'paper_pdf_page_{page:02d}'
            arguments = [renderer, '-f', str(page), '-l', str(page), '-singlefile',
                         '-scale-to', '1700', '-png', str(paper), str(target)]
            process = subprocess.run(arguments, capture_output=True, text=True)
            image = target.with_suffix('.png')
            renders.append(dict(pdf_page_1based=page, pdf_index_0based=page - 1,
                                actual_exit_code=process.returncode, stderr=process.stderr,
                                path=str(image), sha256=sha(image) if image.exists() else None,
                                arguments=arguments))
    statuses = Counter(row['result'].get('status', 'absent') for row in documents)
    truncations = [row['call_number'] for row in documents if row['result'].get('truncated')]
    failures = [dict(call_number=row['call_number'], source=row['arguments'], result=row['result'])
                for row in documents if row['result'].get('status') != 'ok']
    paper_rows = [row for row in documents if 'pdf_page_1based' in row]
    metadata = dict(status='captured_primary_sources_and_real_native_readbacks',
                    completed_at=now(), source_commit=protocol['source_commit'],
                    protocol_sha256=sha(protocol_path), source_GET_calls=len(receipts),
                    actual_HTTP_GETs_including_redirects=sum(r['actual_HTTP_GETs_including_redirects'] for r in receipts),
                    source_files=len(receipts), source_bytes=sum(r['bytes'] for r in receipts),
                    all_source_status_200=all(r['status'] == 200 for r in receipts),
                    all_expected_source_hashes_match=all(r['expected_sha256_matches'] for r in receipts),
                    reference_R_files_executed_or_imported=0,
                    native_DocReader_actual_calls=len(documents),
                    native_DocReader_paper_calls=len(paper_rows),
                    native_DocReader_status_counts=dict(statuses),
                    native_DocReader_truncated_calls=truncations,
                    native_DocReader_failures=failures,
                    paper_pdf_pages=61,
                    paper_pages_read_once_exactly=[r['pdf_page_1based'] for r in paper_rows] == list(range(1, 62)),
                    paper_version='University working-paper version April2017,not assumed identical publisher PDF',
                    native_text_success_does_not_certify_math_glyphs=True,
                    text_extraction_limit='Some formula glyphs can be omitted by PDF text extraction;selected method pages rendered for independent visual reading',
                    formula_and_time_source_locations=[
                        dict(pdf_page_1based=10, printed_page=9, topic='Observed log-price/half-spread model and assumptions'),
                        dict(pdf_page_1based=11, printed_page=10, topic='Definition1 midrange and forward-day midpoint proxy'),
                        dict(pdf_page_1based=13, printed_page=12, topic='Theorem1 squared-spread moment'),
                        dict(pdf_page_1based=14, printed_page=13, topic='Equations10/11 monthly versus two-day correction'),
                        dict(pdf_page_1based=20, printed_page=19, topic='AR2 bad-day carry/source empirical method'),
                        dict(pdf_page_1based=21, printed_page=20, topic='Minimum12 applicable days and footnote13 definition')],
                    renders=renders, visual_review_status='pending_explicit_image_inspection',
                    source_R_AR2='q[u]=4*(c[u-1]-eta[u-1])*(c[u-1]-eta[u]);sqrt(max(q,0));rmean',
                    source_R_units='Direct square-root log-spread number;no exp or tanh transformation;APIstates.01is1percent',
                    source_width_contract='rfun scalar width subtracts shift1 forAR2;endpointvector uses endpoint differences',
                    source_paper_bad_day_contract='Carry prior high/low/close on no-trade/zero-range days;not used locally',
                    source_paper_minimum_contract='At least12applicableDAYS;positive close/high/low/range/volume',
                    local_pair_minimum_contract='At least12completevalidtwo-dayPAIRS;stricter local adaptation,not paper-equivalent day count',
                    local_clock_contract='Known right-endu belongscompletedmonth;center-dayt cannot useeta[t+1]untilnextclose',
                    predictive_direction_proven_by_source=False,
                    source_direction_limit='Paper is a spread-measurement/liq-risk study;negative-alpha sign is frozen local hypothesis',
                    source_capture_certifies_historical_first_seen=False,
                    no_network_retries=True, new_market_requests=0,
                    new_dividend_requests=0, new_corporate_action_requests=0)
    save(HERE / 'source_metadata.json', metadata)
    print('NATIVE_AR2_SOURCE_CAPTURE_TERMINAL', len(receipts), len(documents), dict(statuses),
          'truncated', truncations, 'failures', len(failures), flush=True)


if __name__ == '__main__':
    main()
