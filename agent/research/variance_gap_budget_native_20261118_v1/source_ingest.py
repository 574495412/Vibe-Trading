"""Copy already captured method documents and ingest through native DocReader.

There is no network code in this handoff. The two historical source GETs
precede this study's protocol. Source renders are copied, not recreated, and
are tied to the unchanged source PDF digest. No strategy/state/account math
or financial, dividend or corporate-action data acquisition belongs here.
"""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import shutil

from pypdf import PdfReader

from common import HERE, read, save, sha


def now():
    return datetime.now(timezone.utc).isoformat()


def main():
    protocol = HERE / 'protocol.json'
    assert sha(protocol) == '5975844caed38ef0c93f6118f166651b9b3d7dd5fabfe87b8e7899fdf07be103'
    source_protocol = read(protocol)['source_paper']
    origin = Path('/tmp/vibe_vrp_source_audit_20261117')
    reference_dir = HERE / 'references'
    reference_dir.mkdir(exist_ok=False)
    discovery_receipts = read(origin / 'receipts.json')
    assert len(discovery_receipts) == 2
    expected = {
        'BTZ_2008_CREATES48.pdf': dict(sha256=source_protocol['sha256'],
                                     url=source_protocol['url'], pages=43),
        'BZ_2007_FEDS11.pdf': dict(sha256='2cdb6e3ff5ea0f708a6f02f9e0146f413e6a3a831d0be6e19bdcc3f1cb26d142',
                                 url='https://www.federalreserve.gov/pubs/feds/2007/200711/200711pap.pdf', pages=33)}
    transfers = []

    def exact_copy(source, target):
        assert source.is_file() and not target.exists()
        before = sha(source)
        shutil.copyfile(source, target)
        assert sha(source) == sha(target) == before
        transfers.append(dict(origin=str(source), path=str(target), bytes=target.stat().st_size,
                              sha256=before, copied_at=now(), byte_exact=True))

    exact_copy(origin / 'receipts.json', reference_dir / 'discovery_receipts.json')
    receipts = []
    for original in discovery_receipts:
        name = original['name']
        assert name in expected and original['status'] == 200
        source = Path(original['path'])
        assert source == origin / name
        assert sha(source) == original['sha256'] == expected[name]['sha256']
        assert original['url'] == expected[name]['url']
        assert source.stat().st_size == original['bytes']
        target = reference_dir / name
        exact_copy(source, target)
        assert len(PdfReader(target).pages) == expected[name]['pages']
        receipts.append(dict(name=name, url=original['url'], status=original['status'],
                             bytes=original['bytes'], sha256=original['sha256'], path=str(target),
                             discovery_path=original['path'], original_receipt=original,
                             request_phase='discovery_before_current_protocol',
                             original_exact_request_timestamp_not_recorded=True,
                             current_ingestion_HTTP_requests=0,
                             historical_first_seen_certified=False))
    save(HERE / 'source_receipts.json', receipts)
    renders = []
    for page in [17, 18, 19, 20]:
        name = f'BTZ_pdf_page_{page}.png'
        exact_copy(origin / name, reference_dir / name)
        renders.append(dict(pdf_page_1based=page, pdf_index_0based=page - 1,
                            printed_page=page - 3, path=str(reference_dir / name),
                            sha256=sha(reference_dir / name),
                            source_pdf_sha256=source_protocol['sha256'],
                            rendered_in_prior_discovery=True,
                            explicitly_viewed_in_prior_discovery=True,
                            current_study_rerender=False,
                            current_study_new_image_review_claimed=False))
    save(HERE / 'source_handoff.json', dict(
        status='byte_exact_copy_from_preprotocol_discovery', copied_at=now(),
        protocol_sha256=sha(protocol), origin=str(origin), transfers=transfers,
        original_receipts_copy='references/discovery_receipts.json',
        original_receipts_sha256=sha(origin / 'receipts.json'),
        source_GET_calls_in_prior_discovery=2, current_HTTP_requests=0,
        current_render_calls=0, renders=renders,
        source_discovery_before_protocol=True,
        no_deleted_or_modified_originals=True))
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    reader = DocReaderTool()
    documents = []

    def read_page(name, page, scope):
        target = reference_dir / name
        arguments = dict(file_path=str(target), pages=str(page))
        row = dict(call_number=len(documents) + 1, arguments=arguments,
                   pdf_page_1based=page, pdf_index_0based=page - 1,
                   source_sha256=sha(target), scope=scope, requested_at=now())
        result = json.loads(reader.execute(**arguments))
        row.update(result=result, completed_at=now())
        documents.append(row)
        save(HERE / 'native_document_readback.json', documents)
        print('VARIANCE_GAP_NATIVE_SOURCE_PAGE', len(documents), name, page,
              result.get('status'), result.get('char_count'), result.get('truncated'), flush=True)

    for page in range(1, 44):
        read_page('BTZ_2008_CREATES48.pdf', page, 'primary_paper_all43pages_once')
    # Earlier version is contrast evidence, not a second full-paper reading.
    for page in [2, 9]:
        read_page('BZ_2007_FEDS11.pdf', page, 'earlier_version_selected_pages_only')
    primary = [r for r in documents if r['scope'] == 'primary_paper_all43pages_once']
    early = [r for r in documents if r['scope'] == 'earlier_version_selected_pages_only']
    assert len(documents) == 45 and [r['pdf_page_1based'] for r in primary] == list(range(1, 44))
    statuses = Counter(r['result'].get('status', 'absent') for r in documents)
    failed = [r['call_number'] for r in documents if r['result'].get('status') != 'ok']
    truncated = [r['call_number'] for r in documents if r['result'].get('truncated')]
    metadata = dict(
        status='source_copy_and_native_ingestion_complete', completed_at=now(),
        protocol_sha256=sha(protocol), source_ingest_script_sha256=sha(Path(__file__)),
        discovery_before_protocol=True, source_GET_calls_in_prior_discovery=2,
        current_HTTP_requests=0, current_network_retries=0,
        source_files=2, source_bytes=sum(r['bytes'] for r in receipts),
        all_discovery_status_200=True, all_source_hashes_match=True,
        primary_source=dict(name='BTZ_2008_CREATES48.pdf',
                            authors=['Bollerslev', 'Tauchen', 'Zhou'],
                            version='July2008', series='CREATES2008-48',
                            first_draft='September2006', pdf_pages=43,
                            source_sha256=expected['BTZ_2008_CREATES48.pdf']['sha256'],
                            not_assumed_same_bytes_as_2009_journal=True),
        earlier_source=dict(name='BZ_2007_FEDS11.pdf', authors=['Bollerslev', 'Zhou'],
                            version='December2006', series='FEDS2007-11', pdf_pages=33,
                            source_sha256=expected['BZ_2007_FEDS11.pdf']['sha256'],
                            native_pages_read=[2, 9], full_earlier_paper_native_read_claimed=False),
        native_DocReader_actual_calls=len(documents),
        native_DocReader_primary_calls=len(primary),
        native_DocReader_earlier_selected_calls=len(early),
        native_DocReader_status_counts=dict(statuses),
        native_DocReader_failed_call_numbers=failed,
        native_DocReader_truncated_call_numbers=truncated,
        primary_all43pages_called_exactly_once=True,
        native_text_success_does_not_certify_all_formula_glyphs=True,
        renders=renders, current_renders=0,
        visual_method_evidence='Four prior-discovery explicit view_image inspections;exact PNG/PDF hash-bound copies,not new rendering or full43pagevisualreading',
        method_locations=[
            dict(pdf_page_1based=17, printed_page=14, topic='Equation21 realized squared log-return sum on past interval'),
            dict(pdf_page_1based=18, printed_page=15, topic='Equation22 IV-RV and distinct IV-expectedfutureRV'),
            dict(pdf_page_1based=19, printed_page=16, topic='NewVIX squared and SPXfive-minute intraday observations'),
            dict(pdf_page_1based=20, printed_page=17, topic='Overnight component and monthlyvariance percentage-squared units')],
        paper_method=dict(IV='Risk-neutral expected total variation over[t,t+1]',
                          RV='Realized past[t-1,t]SPXfive-minute squaredlogreturns plusclose-openovernight',
                          observed_variance_difference='VRP=IV-RV',
                          expected_variance_risk_premium='EVRP=IV-E_t[RV_t+1],not substituted here',
                          relation='Higher observed premium predicts higher futuremarketreturn in source regressions',
                          horizons='Monthly observations;h1..24months;strongest intermediate quarterly horizon',
                          not_a_published_zero_threshold_budget_strategy=True),
        local_hypothesis=dict(
            IV='(VIX_points/100)^2/12',
            RV='Sum of squared daily log price-close relatives over completed calendar month',
            unit_factor='1/12 is frozen approximate monthly unit convention,not an exactquoted source formula or exact30day annual fraction',
            underlying='Unadjusted YahooSPYquote.close proxy,not sourceSPX5min',
            raw_price_limit='SPYex-dividend quote price movements remaininproxy;no total_return/adjclose/dividend substitution',
            threshold='Finite gap>0 impliesbudget1;finitegap<=0,includingexactzero,implies.5;UNKNOWNdoesnotimply.5',
            policy_source='Zero cutoff,.5/1weights,monthlyUS495basketandnextopenexecution are frozen local choices',
            paper_daily_data_limit='Source reports weaker results with low-frequency realizedvariance substitutes',
            source_returns_reproduced=False, short_options_or_variance_swap_strategy=False),
        new_gap_states_computed_by_this_script=0,
        new_Registry_or_FA_calls_by_this_script=0,
        new_accounts_or_benches_by_this_script=0,
        historical_first_seen_certified=False, new_market_requests=0,
        new_dividend_requests=0, new_corporate_action_requests=0,
        no_owner_or_protocol_changes=True)
    save(HERE / 'source_metadata.json', metadata)
    print('VARIANCE_GAP_SOURCE_INGEST_TERMINAL', len(transfers), len(documents),
          dict(statuses), 'failed', failed, 'truncated', truncated, flush=True)


if __name__ == '__main__':
    main()
