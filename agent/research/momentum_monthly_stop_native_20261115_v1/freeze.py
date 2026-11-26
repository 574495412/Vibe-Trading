"""Freeze original financial contract and new risk rule before native accounts."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

import yaml

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read(p):
    return json.loads(Path(p).read_text())


def save(p, x):
    Path(p).write_text(json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def main():
    assert not (HERE / 'protocol.json').exists()
    assert '51 passed' in (HERE / 'tests_passed.log').read_text()
    prior = read(HERE.parent / 'vix_term_structure_native_20261115_v1/protocol.json')
    runs = prior['baseline_runs']; inputs = {}; financial = {}
    for cost, name in runs.items():
        run = Path(name); cfg = read(run / 'config.json')
        assert cfg['us_commission'] == (.003 if cost == 'standard' else .006)
        assert cfg['slippage_us'] == (.001 if cost == 'standard' else .002)
        assert not any(e['kind'] in {'dividend', 'cash_dividend'} for e in cfg['us_corporate_actions'])
        for path in [run / 'config.json', run / 'code/signal_engine.py', run / 'data_bridge.yaml']:
            inputs[str(path)] = sha(path)
        for s in yaml.safe_load((run / 'data_bridge.yaml').read_text())['sources']:
            inputs[s['path']] = sha(s['path'])
        original = read(HERE.parent / 'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
        financial[cost] = {str(Path(n).relative_to(run)): h for n, h in original.items() if Path(n).is_relative_to(run)}
        assert len(financial[cost]) == 7
        for n, h in financial[cost].items():
            assert sha(run / n) == h
    nodes = ast.parse((Path(runs['standard']) / 'code/signal_engine.py').read_text()).body
    monthly = next(ast.literal_eval(n.value) for n in nodes if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'EXPOSURE_BY_EXECUTION' for t in n.targets))
    pages = read(HERE / 'references/native_document_pages.json')
    flags = sorted({r['result'].get('ocr_quality', {}).get('quality_flag') for r in pages})
    assert len(pages) == 43 and flags == ['no_ocr_needed']
    save(HERE / 'source_review.json', dict(primary_version='October2014conference,not2016revision',
        native_full_page_extraction=43, method_pages_read=[1,2,3,4,5,6,7,8,9],
        visual_page7='references/method_page7.png', true_reader_quality_flags=flags,
        correction='read_sources.native_reader_issues mistakenly counted no_ocr_needed as issue;all43text layers usable,noOCRneeded',
        source_reference='prior month-end close;fixed10%;monthly longshort formation;same-day boundary assumption in2014',
        github_difference='Actual kernel uses first-dayopen/fallbackchain,README says priorclose;3/6/9/12monthholding and costs differ;not paper replication',
        local_causal_adaptation='completed close only,actual nextopen,original stocks/monthlyTop10drop1/adaptivebudget,no shorts/Tbill/dividends',
        source_code_reused=False, source_account_algorithm_executed=False))
    save(HERE / 'protocol.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        head=subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
        source_url='https://www.cicfconf.org/sites/default/files/paper_811.pdf',
        source_commit='93787152b509140e840020a6ccd2cc913d904c2c', baseline_runs=runs,
        source_paper_version='October2014 conference;not2016revision', monthly=monthly,
        rule='Month-end reference times0.90;completed daily close at/below threshold;native nextopen exit;no same-month reentry;reset at nextmonth',
        local_extension_not_original_paper_replication=True,
        policies=dict(control='Original frozen account,month-stop disabled',stop='Same original monthly account plus explicit native month_reference_loss10'),
        costs=['standard','stress'], original_financial_hashes=financial,
        contract='USD10000/fixed2022US495+8execution successors/2023Apr3-2026Sep30/unlevered whole shares/native settlement/all cash dividends excluded/original fees',
        target=dict(calendar_cagr_min=.5, max_drawdown_max=.25),
        no_rescue='No threshold,reference,ranking,budget,window,cost,holding or reinvestment rescue after outcomes. Unsupported held lineage staysUNKNOWN.',
        new_factor_analysis_calls=0, new_Registry_definitions=0, independent_OOS=False,
        new_market_or_action_requests=0, orders=0, services_changed=False))
    save(HERE / 'prepared.json', dict(monthly=monthly, original_executions=list(monthly),
        stock_prices_from_original_native_bridge=True, stop_states_not_precomputed=True))
    owners = [ROOT / n for n in ['agent/backtest/engines/equity_profit_guard.py',
        'agent/backtest/engines/monthly_price_stop.py','agent/backtest/engines/monthly_price_stop.md',
        'agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py','agent/backtest/engines/us_cash_account.py',
        'agent/backtest/runner.py','agent/src/tools/backtest_tool.py','agent/src/tools/autopilot_tool.py',
        'agent/src/tools/sdm_register_tool.py','agent/src/skills/strategy-dev-manager/SKILL.md',
        'agent/tests/test_monthly_price_stop.py','agent/tests/test_equity_profit_guard.py','agent/tests/test_stepped_profit_guard.py']]
    owners += list(HERE.glob('*.py')) + [HERE / 'tests_passed.log', HERE / 'protocol.json', HERE / 'source_review.json']
    owners += [p for p in (HERE / 'references').iterdir() if p.is_file()]
    save(HERE / 'implementation_freeze.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        before_native_accounts=True, owner_hashes={str(p): sha(p) for p in owners}, input_hashes=inputs))
    print('FROZEN_MONTHLY_STOP', sha(HERE / 'protocol.json'), 'native_input_files', len(inputs), flush=True)


if __name__ == '__main__':
    main()
