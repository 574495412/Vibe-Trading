"""Ingest exact, previously captured references through native DocReader.

This handoff makes no HTTP requests, imports no archived strategy source, and
does not calculate signals, recursive allocations, wealth or account results.
The original discovery receipts and failed interpreter attempt remain intact.
"""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path


HERE = Path(__file__).resolve().parent
PIN = '953b6403f824f2c14a16221ea01a435d5dcd57f35ad6452db6a12eec5336ea7b'
EXPECTED = {
    'anticor.py': '16de088fb5cab2819f555c32108bf98d61e499521ad000a60302964c7f091747',
    'tools.py': '554830e6a055af3de7f18b546984ca1518c1a759d3c6f2632ed801bb1eff38d9',
    'algo.py': '458e0c9e23831dd4234202066135eba662ca6d3f0e2a4f0656ef10f5ef021bea',
    'LICENSE': 'b93ccacd5e068d6a1acd485b87e7ec1db93e375f55c0557a643b9e0b9e864985',
    'BorodinEG03.pdf': 'f68e3298503ea1f834f58032a75c4fba3ad6c5667e76313c48d802ca4e5ae351',
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


def now():
    return datetime.now(timezone.utc).isoformat()


def main():
    assert sha(HERE / 'protocol.json') == PIN
    refs = HERE / 'references'
    original = refs / 'source_receipts.json'
    original_hash = sha(original)
    receipts = json.loads(original.read_text())
    assert len(receipts) == 5
    normalized = []
    for item in receipts:
        name = Path(item['path']).name
        target = refs / name
        assert name in EXPECTED
        assert item['status'] == 200 and sha(target) == EXPECTED[name] == item['sha256']
        assert target.stat().st_size == item['bytes']
        normalized.append({
            **item, 'path': str(target), 'original_receipt': item,
            'discovery_path': item['path'],
            'request_phase': ('discovery_before_this_protocol'
                              if item['kind'] == 'fresh_direct_get'
                              else 'earlier_CORN_capture_exactly_copied_in_discovery'),
            'current_ingestion_HTTP_requests': 0,
            'original_receipt_file': str(original),
            'original_receipt_sha256': original_hash,
            'historical_first_seen_certified': False,
        })
    save(HERE / 'source_receipts.json', normalized)

    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    reader = DocReaderTool()
    parts_dir = refs / 'native_parts'
    parts_dir.mkdir(exist_ok=False)
    calls, parts = [], []

    def native_read(arguments, **details):
        row = dict(call_number=len(calls) + 1, arguments=arguments,
                   requested_at=now(), **details)
        try:
            result = json.loads(reader.execute(**arguments))
        except Exception as error:
            row.update(completed_at=now(), raised=repr(error))
            calls.append(row)
            save(HERE / 'native_document_readback.json', calls)
            raise
        row.update(completed_at=now(), result=result)
        calls.append(row)
        save(HERE / 'native_document_readback.json', calls)
        print('ANTICOR_NATIVE_DOC', row['call_number'], details['source_name'],
              details.get('pdf_page_1based', details.get('part')),
              result.get('status'), result.get('char_count'), result.get('truncated'), flush=True)
        assert result.get('status') == 'ok' and result.get('truncated') is False
        return result

    for name in ['anticor.py', 'tools.py', 'algo.py', 'LICENSE']:
        source = refs / name
        text = source.read_text()
        chunks = [text[i:i + 12000] for i in range(0, len(text), 12000)]
        assert ''.join(chunks) == text
        for i, chunk in enumerate(chunks):
            part = parts_dir / f'{name}.{i + 1}.txt'
            part.write_text(chunk)
            result = native_read(dict(file_path=str(part)), source_name=name,
                source_sha256=sha(source), part=i + 1, part_count=len(chunks),
                char_start=i * 12000, char_end=i * 12000 + len(chunk),
                scope='full_source_text_exact_nonoverlapping_chunks')
            assert result['text'] == chunk and result['char_count'] == len(chunk)
            parts.append(dict(path=str(part), sha256=sha(part), source_name=name,
                source_sha256=sha(source), part=i + 1, char_start=i * 12000,
                char_end=i * 12000 + len(chunk)))

    paper = refs / 'BorodinEG03.pdf'
    for page in range(1, 9):
        result = native_read(dict(file_path=str(paper), pages=str(page)),
            source_name=paper.name, source_sha256=sha(paper),
            pdf_page_1based=page, pdf_index_0based=page - 1,
            scope='all_eight_pdf_pages_one_native_call_each')
        assert result.get('total_pages') == 8 and result.get('pages_read') == 1
        assert result.get('ocr_pages') == 0 and result.get('skipped_pages') == 0
    assert len(calls) == 13 and len(parts) == 5
    assert sha(original) == original_hash and sha(HERE / 'protocol.json') == PIN
    render = refs / 'BorodinEG03_page4.png'
    metadata = dict(
        status='complete_native_source_readback', completed_at=now(),
        protocol_sha256=PIN, source_files=5, source_commit='00af0d4ce30c184a212203c3dcb2cb76a820f925',
        sources=normalized, text_parts=parts, native_DocReader_calls=len(calls),
        native_text_calls=5, native_PDF_calls=8,
        native_status_counts=dict(Counter(c['result']['status'] for c in calls)),
        truncated_calls=0, OCR_pages=0, skipped_pages=0,
        original_receipts_untouched=True, original_receipts_sha256=original_hash,
        prior_discovery_fresh_script_GETs=2, earlier_CORN_sources_copied=3,
        current_ingestion_HTTP_requests=0, current_render_calls=0,
        prior_initial_capture_failure=dict(
            path=str(refs / 'capture_initial_attempt.json'),
            sha256=sha(refs / 'capture_initial_attempt.json'),
            actual_exit_code=1, error='system python has no requests',
            before_any_HTTP_or_source_write=True,
            subsequent_existing_project_venv_capture_actual_exit_code=0),
        prior_method_render=dict(path=str(render), sha256=sha(render),
            source_pdf_sha256=sha(paper), pdf_page_1based=4, pdf_index_0based=3,
            rendered_and_explicitly_viewed_in_preprotocol_discovery=True,
            current_study_rerender=False,
            original_render_exit_code=0,
            original_render_warning='Fontconfig cannot load default config file'),
        source_license='Feedback MIT (FMIT), includes feedback clause; not ordinary MIT',
        archived_source_imported_or_executed=False, outbound_feedback_messages=0,
        source_reference_only_independent_native_mathematics=True,
        fixed_source_bytes_pre2023_certified=False,
        source_method=dict(window=30, branch='Python', input='raw close ratios',
            correlation='current_window_i versus previous_window_j',
            recursive_weight_price_drift=False, initial='uniform',
            numba='docstring only, no import/decorator/call in this pinned source',
            weave='legacy optional branch, excluded by frozen protocol',
            source_B_last_row_uses_penultimate_input_row=True,
            terminal_target_requires_last_asof_update=True),
        paper=dict(version='source-linked eight-page conference preprint; not certified 2005 edition',
            all_pages_natively_read=True, method_pdf_page=4,
            journal_16page_version_not_downloaded_or_read=True,
            source_docstring_year_2005_not_certified=True,
            differs_from_Git=['log relatives', 'old_i versus current_j correlation',
                              'uses drifted postclose portfolio'],
            no_paper_performance_reproduction=True),
        local_adaptations=[
            'actual adjacent calendar relatives, firstNaN, no synthetic1 or ffill',
            'any incomplete historical60-row matrix causes zero transfers for that date',
            'final complete60-row matrix mandatory; otherwise UNKNOWN',
            'infinite correlation UNKNOWN rather than source nan_to_num huge value',
            'funded monthlyTop10, uniform fullhistory replay per selected universe, monthly execution',
            'explicit mass/negative/finite guards without renormalization or clipping'],
        financial_or_SEC_or_market_or_event_requests=0,
        new_features_or_accounts_in_this_script=0,
    )
    save(HERE / 'source_metadata.json', metadata)
    print('ANTICOR_SOURCE_INGESTED', len(calls), 'calls', 'HTTP=0', flush=True)


if __name__ == '__main__':
    main()
