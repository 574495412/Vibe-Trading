"""Primary-document admission and synthetic path witnesses only; no account."""
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import urllib.request

from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2,
                                      allow_nan=False) + '\n')


def touches(path, level):
    """Exact times at a price on a specified piecewise-linear witness path."""
    values = []
    for i, (left, right) in enumerate(zip(path, path[1:])):
        if left == right:
            if left == level:
                values.append(Fraction(i))
        elif min(left, right) <= level <= max(left, right):
            values.append(Fraction(i) + Fraction(level - left, right - left))
    return sorted(set(values))


def validate_ohlc(path, expected):
    actual = dict(open=path[0], high=max(path), low=min(path), close=path[-1])
    assert actual == expected, (actual, expected)


def synthetic_witnesses():
    # These witnesses establish missing information, not an executable source
    # interpretation. In particular they do not assume a same-bar reentry rule.
    case1_bar = dict(open=100, high=112, low=88, close=100)
    case1 = []
    for name, path in [('high_first', [100, 112, 88, 100]),
                       ('low_first', [100, 88, 112, 100])]:
        validate_ohlc(path, case1_bar)
        up, down = touches(path, 110)[0], touches(path, 90)[0]
        case1.append(dict(path=name, prices=path, first_breakout='long' if up < down else 'short',
                          upper_touch_time=str(up), lower_touch_time=str(down)))
    assert {v['first_breakout'] for v in case1} == {'long', 'short'}

    case2_bar = dict(open=105, high=112, low=99, close=111)
    case2 = []
    for name, path in [('low_before_entry', [105, 99, 112, 111]),
                       ('low_after_entry', [105, 112, 99, 111])]:
        validate_ohlc(path, case2_bar)
        entry = touches(path, 110)[0]
        later_stops = [t for t in touches(path, 100) if t > entry]
        case2.append(dict(path=name, prices=path, entry_touch_time=str(entry),
            first_virtual_trade_stopped_on_entry_day=bool(later_stops),
            stop_after_entry_time=str(later_stops[0]) if later_stops else None))
    assert {v['first_virtual_trade_stopped_on_entry_day'] for v in case2} == {False, True}

    case3_bar = dict(open=105, high=112, low=104, close=111)
    # This is propagation of an unresolved historical winner/loser state, not a
    # claim that case2 alone produces a completed profitable alternative trade.
    case3 = [dict(last_regular_breakout='loser', selected_trigger=110,
                  trigger_reached=True),
             dict(last_regular_breakout='winner', selected_trigger=120,
                  trigger_reached=False)]
    for branch in case3:
        assert branch['trigger_reached'] == (case3_bar['high'] >= branch['selected_trigger'])
    assert case3[0]['trigger_reached'] != case3[1]['trigger_reached']
    return dict(status='passed', synthetic_cases=3, explicit_intraday_path_witnesses=4,
        historical_state_gate_branches=2, cases=[
            dict(id='dual_direction_breakout_order', ohlc=case1_bar,
                 upper_trigger=110, lower_trigger=90, witnesses=case1,
                 conclusion='Daily OHLC does not identify the first regular breakout direction.'),
            dict(id='entry_then_2N_stop_order', ohlc=case2_bar,
                 long_trigger=110, entry_N=5, initial_2N_stop=100, witnesses=case2,
                 conclusion='The first hypothetical trade may or may not stop on its entry day; later reentry is deliberately unspecified.'),
            dict(id='uncertain_history_propagates_to_20_vs_55_gate', ohlc=case3_bar,
                 upper20=110, upper55=120, historical_result_set=['winner', 'loser'],
                 branches=case3, conditional_state_propagation_only=True,
                 conclusion='An unresolved prior result cannot be replaced by loser, winner, or actual funded PnL.')],
        non_exhaustive=True, two_simple_paths_not_a_full_intraday_reachability_proof=True,
        no_financial_NAV=True,
        important_non_counterexample='An existing long with a profitable ten-day exit above entry and a 2N stop below entry has nested levels. With an open above that exit and continuous price, the profitable exit is crossed first; touching both low levels is not automatically ambiguous. Gaps require the actual open-price contract.')


def main():
    protocol = json.loads((HERE / 'protocol.json').read_text())
    assert not (HERE / 'source_receipt.json').exists()
    primary = Path(protocol['source_primary']['existing_path'])
    assert sha(primary) == protocol['source_primary']['sha256']
    assert json.loads(Path(protocol['old_System2']['protocol_path']).read_text())['source_case_target_eligible'] is False
    freeze = json.loads((HERE / 'execution_freeze.json').read_text())
    for path, digest in freeze['old_owners_and_evidence'].items():
        assert sha(path) == digest, path
    refs = HERE / 'references'
    refs.mkdir()
    item = protocol['current_official_document']
    requested_at = datetime.now(timezone.utc).isoformat()
    request = urllib.request.Request(item['url'], headers={
        'User-Agent': 'Mozilla/5.0 quantitative research source admission'})
    with urllib.request.urlopen(request, timeout=40) as response:
        body = response.read(item['maximum_bytes'] + 1)
        status, final_url = response.status, response.url
        headers = {k: v for k, v in response.headers.items()
                   if k.lower() in {'content-type', 'last-modified', 'etag'}}
    assert status == 200 and len(body) <= item['maximum_bytes']
    raw = refs / 'current_turtle_system_rules.html'
    raw.write_bytes(body)
    text = body.decode('utf-8')
    save('source_receipt.json', dict(url=item['url'], final_url=final_url,
        status=status, bytes=len(body), sha256=sha(raw), path=str(raw),
        requested_at=requested_at, captured_at=datetime.now(timezone.utc).isoformat(),
        headers=headers, actual_GET_requests=1,
        matches_prior_discovery=sha(raw) == item['prior_readonly_discovery_sha256'],
        historical_firstseen_certified=False,
        primary_PDF_reused_without_copy_or_new_GET=protocol['source_primary']))

    # Native DocReader currently treats HTML as text and limits each reply to
    # 15000 characters. Exact contiguous source parts avoid silent truncation.
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS'] = str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    parts = refs / 'raw_html_parts'
    parts.mkdir()
    receipts = []
    recovered = []
    for offset in range(0, len(text), 14000):
        value = text[offset:offset + 14000]
        path = parts / ('part_%03d.html' % (len(receipts) + 1))
        path.write_text(value)
        result = json.loads(DocReaderTool().execute(file_path=str(path)))
        receipts.append(dict(start_character_inclusive=offset,
            end_character_exclusive=offset + len(value), path=str(path),
            sha256=sha(path), actual_native_tool='read_document', result=result))
        save('native_document_readback.json', receipts)
        assert result['status'] == 'ok' and result['truncated'] is False
        assert result['text'] == value and result['char_count'] == len(value)
        recovered.append(result['text'])
    assert ''.join(recovered) == text
    assert hashlib.sha256(''.join(recovered).encode('utf-8')).hexdigest() == sha(raw)
    soup = BeautifulSoup(text, 'html.parser')
    main_element = soup.find('main')
    assert main_element is not None
    main_text = main_element.get_text('\n', strip=True)
    (refs / 'current_turtle_system_rules_main.txt').write_text(main_text)
    save('source_text_derivation.json', dict(raw_source_sha256=sha(raw),
        raw_source_bytes=len(body), source_characters=len(text),
        native_DocReader_calls=len(receipts), all_native_status_ok=True,
        all_parts_nontruncated=True, exact_full_raw_source_reassembled=True,
        derivation='BeautifulSoup HTML parser, complete main element text, no source-code execution',
        main_text_characters=len(main_text),
        main_text_sha256=sha(refs / 'current_turtle_system_rules_main.txt')))
    required = ['lastTradeProfit', 'theoreticalPosition', 'theoreticalEntryPrice',
                'After Instrument Day', 'regular', 'Entry Failsafe', '18', '-0.4', '1.8']
    assert all(token in main_text for token in required)
    witnesses = synthetic_witnesses()
    save('synthetic_counterexamples.json', witnesses)
    for path, digest in freeze['old_owners_and_evidence'].items():
        assert sha(path) == digest, path
    result = dict(status='SOURCE_ADMISSION_UNKNOWN_NOT_UNIQUE',
        diagnostic_checks_status='passed', diagnostic_checks_failed=0,
        actual_source_GET_calls=1, actual_source_GET_200=1,
        source_bytes=len(body), source_sha256=sha(raw),
        actual_native_DocReader_calls=len(receipts),
        native_DocReader_ok_nontruncated_calls=len(receipts),
        synthetic_cases=3, synthetic_checks_passed=3,
        explicit_intraday_path_witnesses=4, historical_gate_branches=2,
        source_exact_daily_OHLC_implementation_admitted=False,
        new_financial_owners=0, new_Registry_definitions=0, factor_analysis_calls=0,
        hypotheses=0, configuration_or_scaffold_calls=0, SignalEngine_backtests=0,
        actual_accounts=0, actual_initial_benches=0,
        calendar_CAGR=None, maximum_drawdown=None,
        old_System2_target_eligible=False,
        old_System2_files_unchanged=True, primary_PDF_copied=False,
        new_stock_quote_requests=0, new_event_requests=0,
        orders=0, deployments=0, services_changed=0,
        complete_checkpoint=True, goal_complete=False,
        next_gate='A new separately frozen local interpretation or input contract is required before features/accounts; no post-result interpretation switches.')
    save('results.json', result)
    print(json.dumps(result, allow_nan=False), flush=True)


if __name__ == '__main__':
    main()
