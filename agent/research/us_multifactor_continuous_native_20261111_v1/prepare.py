"""Freeze a continuous native account experiment; no external data requests."""
from copy import deepcopy
import csv
from datetime import datetime, timezone
import math
from pathlib import Path
import numpy as np
import yaml
from common import HERE, STUDIES, read, save, sha
from epoch_inputs import splice_rows

PARENT = STUDIES / 'us_factor_holding_horizons_native_20261111_v1'


def csv_rows(path):
    with Path(path).open(newline='') as f:
        return list(csv.DictReader(f))


def write_rows(path, rows):
    with Path(path).open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    assert not (HERE / 'protocol.json').exists(), 'Already frozen'
    parents = {c: read(PARENT / f'runtime/inputs_{c}/prepared.json') for c in ('early', 'later')}
    markets = {c: p['markets']['US'] for c, p in parents.items()}
    configs = {c: read(m['base_config']) for c, m in markets.items()}
    dated = {'artifact_id', 'bench_type', 'codes', 'start_date', 'evaluation_start_date',
             'end_date', 'rebalance_mask', 'us_corporate_actions', 'us_settlement_dates'}
    differences = [k for k in configs['early'].keys() | configs['later'].keys()
                   if configs['early'].get(k) != configs['later'].get(k)]
    assert set(differences) <= dated, differences
    source_hashes = {}
    source_maps, source_rows = {}, {}
    for cohort, market in markets.items():
        for name in ('bridge', 'base_config', 'budget_path'):
            expected = market[{'bridge': 'bridge_sha256', 'base_config': 'base_config_sha256', 'budget_path': 'budget_sha256'}[name]]
            assert sha(market[name]) == expected
            source_hashes[market[name]] = expected
        for path, digest in market['input_hashes'].items():
            assert sha(path) == digest, path
            source_hashes[path] = digest
        path = PARENT / f'runtime/inputs_{cohort}/prepared.json'
        source_hashes[str(path)] = sha(path)
        sources = yaml.safe_load(Path(market['bridge']).read_text())['sources']
        source_maps[cohort] = {s['symbol']: s for s in sources}
        source_rows[cohort] = {s['symbol']: csv_rows(s['path']) for s in sources}

    calendars = {k: v['calendars']['monthly'] for k, v in markets.items()}
    calendar = {k: calendars['early'][k] + calendars['later'][k] for k in ('decisions', 'executions')}
    assert len(calendar['decisions']) == len(set(calendar['decisions'])) == 69
    assert calendar['decisions'] == sorted(calendar['decisions'])
    assert all(d < e for d, e in zip(calendar['decisions'], calendar['executions'], strict=True))
    # This is a unit compatibility diagnostic, not a price correction.
    closes, other_differences = [], []
    for symbol in sorted(source_maps['early'].keys() & source_maps['later'].keys()):
        a = {r['date']: r for r in source_rows['early'][symbol]}.get('2022-12-30')
        b = {r['date']: r for r in source_rows['later'][symbol]}.get('2022-12-30')
        if not a or not b:
            continue
        for field in ('open', 'high', 'low', 'close'):
            x, y = float(a[field]), float(b[field])
            if not (math.isfinite(x) and math.isfinite(y) and x > 0 and y > 0):
                continue
            record = dict(symbol=symbol, field=field, early=a[field], later=b[field], relative_difference=abs(x-y)/x)
            if field == 'close':
                ulp = abs(float(np.spacing(np.float32(x))))
                assert abs(x-y) <= ulp + 1e-12, record
                closes.append(record)
            elif x != y:
                other_differences.append(record)
    assert len(closes) > 450
    save(HERE/'preflight.json', dict(config_differences=sorted(differences),
         shared_boundary_closes=len(closes), maximum_close_relative_difference=max(r['relative_difference'] for r in closes),
         close_compatibility_rule='Within one float32 ULP; retain original strings, no scaling',
         boundary_closes=closes, intrabar_differences=other_differences,
         price_ownership='Earlier quotes before2023-01-03; later from2023-01-03; no forward fill',
         score_ownership='Original decision scores;2022-12-30 score from later source, price from earlier source',
         new_market_requests=0, new_dividend_requests=0, new_event_requests=0))

    protocol = read(PARENT / 'protocol.json')
    protocol = {k: protocol[k] for k in ('factor_ids', 'references', 'costs', 'claim_scenarios', 'native_account_horizons', 'replacement_limit')}
    protocol.update(version=HERE.name, frozen_at=datetime.now(timezone.utc).isoformat(), before_new_native_results=True,
        experiment='Unchanged original three-factor scores; continuous funded native book versus cached restarts and matched-capital fresh-cash references',
        policies={'full': 'Original three-factor monthly Top10/dropout1/budget1, unchanged scores and weights',
                  'benchmark': 'SPY only, same cash engine, starting capital, dates and cost tier; dividends excluded'},
        policy_overrides={'benchmark': {'top_k': 1, 'budget': 1.0}},
        cohorts={
            'continuous': dict(market='US', start='2021-01-04', end='2026-09-30', replay_split='2023-01-01', top_k=10, budget=1., capital=10000, decisions=69, policies=['full', 'benchmark']),
            'matched_later': dict(market='US', start='2023-01-03', end='2026-09-30', replay_split='2025-01-01', top_k=10, budget=1., capital='Continuous full NAV2022-12-30 per cost, same seed for both policies', decisions=45, policies=['full', 'benchmark'])},
        capital_seed_rule='After continuous runs, read actual full NAV on2022-12-30 per cost only; same amount seeds both fresh-cash policies. No synthetic deposit into continuous book.',
        comparison_rule='Descriptive fixed-contract validation, no new alpha qualification. Compare full and SPY within each cost. Retain failures; no parameter tuning or backfill to rescue.',
        primary_robustness_gate='Full continuous calendar CAGR above matched SPY AND drawdown no deeper, in both cost tiers; this does not establish independent OOS or goal completion.',
        limitations=[
            'Observed fixed2020 cohort and cached publisher histories; no independent OOS or certified historical feed availability',
            'No cash dividends in strategy or SPY; account price-return convention, not total shareholder return',
            'Epoch-specific raw OHLC strings retained; intrabar source revisions are not all float precision',
            'Cached event contracts and unknown rights retained unchanged by date; actual unsupported held events fail natively',
            'Fresh cash at matched NAV is a counterfactual reference, not instant liquidation or release of locked claims',
            'Previously failed factor validity and Alpha158/D1 candidates remain failed; continuous account evidence does not reverse those findings',
            'No upstream strategy reproduction claim; official native lifecycle plus existing local cash-account extensions'],
        inputs={p: d for p, d in source_hashes.items()},
        new_market_requests=0, new_dividend_requests=0, new_event_requests=0, new_source_downloads=0,
        independent_oos=False, production_eligible=False, broader_goal_complete=False)
    for name in ('prepare.py','epoch_inputs.py','test_epoch_inputs.py','run_native.py','signal_engine.py','audit_cash.py','target_audit.py','common.py'):
        source_hashes[str(HERE/name)] = sha(HERE/name)
    protocol['inputs'] = source_hashes
    save(HERE/'protocol.json', protocol)

    directory = HERE/'runtime/inputs_continuous'
    directory.mkdir(parents=True, exist_ok=False)
    sources, row_count = [], 0
    decision_set = set(calendar['decisions'])
    for symbol in sorted(source_maps['early'].keys() | source_maps['later'].keys()):
        a = source_rows['early'].get(symbol)
        b = source_rows['later'].get(symbol)
        scores = {}
        for cohort, rows in (('early', a), ('later', b)):
            if rows is not None:
                allowed = set(calendars[cohort]['decisions'])
                scores.update({r['date']:r['score_monthly_full'] for r in rows if r['date'] in allowed})
        rows = splice_rows(a,b,cutover='2023-01-03',start='2020-12-31',end='2026-09-30',scores=scores,decisions=decision_set,symbol=symbol)
        assert rows, symbol
        write_rows(directory/f'{symbol}.csv', rows)
        sample = source_maps['early'].get(symbol) or source_maps['later'][symbol]
        sources.append({**sample, 'path': str(directory/f'{symbol}.csv')})
        row_count += len(rows)
    bridge = directory/'bridge.yaml'
    bridge.write_text(yaml.safe_dump({'sources':sources},sort_keys=False))
    cfg = deepcopy(configs['early'])
    cfg.pop('artifact_id',None); cfg.pop('bench_type',None)
    cfg.update(codes=[s['symbol'] for s in sources],end_date='2026-09-30',rebalance_mask=calendar['executions'])
    cfg['us_settlement_dates'] = sorted(set(configs['early']['us_settlement_dates']) | set(configs['later']['us_settlement_dates']))
    cfg['us_corporate_actions'] = ([e for e in configs['early']['us_corporate_actions'] if e['date']<'2023-01-01'] +
                                   [e for e in configs['later']['us_corporate_actions'] if e['date']>='2023-01-01'])
    assert not any(e['kind']=='dividend' for e in cfg['us_corporate_actions'])
    save(directory/'base_config.json',cfg)
    write_rows(directory/'budget_schedule.csv',[dict(decision=d,execution=e,benchmark='1') for d,e in zip(calendar['decisions'],calendar['executions'],strict=True)])
    for cohort in ('continuous','matched_later'):
        d = HERE/f'runtime/inputs_{cohort}';d.mkdir(parents=True,exist_ok=True)
        if cohort=='continuous':
            m = dict(bridge=str(bridge),bridge_sha256=sha(bridge),base_config=str(directory/'base_config.json'),base_config_sha256=sha(directory/'base_config.json'),
                     budget_path=str(directory/'budget_schedule.csv'),budget_sha256=sha(directory/'budget_schedule.csv'),
                     input_hashes={s['path']:sha(s['path']) for s in sources},calendars={'monthly':calendar},prior_run=markets['early']['prior_run'])
        else:
            m=deepcopy(markets['later'])
            write_rows(d/'budget_schedule.csv',[dict(decision=d0,execution=e,benchmark='1') for d0,e in zip(calendars['later']['decisions'],calendars['later']['executions'],strict=True)])
            m.update(budget_path=str(d/'budget_schedule.csv'),budget_sha256=sha(d/'budget_schedule.csv'))
        save(d/'protocol.json',protocol)
        save(d/'factor_receipts.json',{'reused_unchanged_diagnostics': [{'path':str(PARENT/f'runtime/inputs_{c}/factor_receipts.json'), 'sha256':sha(PARENT/f'runtime/inputs_{c}/factor_receipts.json')} for c in ('early','later')], 'new_factor_analysis_calls':0})
        save(d/'prepared.json',dict(cohort=cohort,protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=source_hashes,markets={'US':m},requires_capital_seed=cohort=='matched_later'))
    save(HERE/'preparation.json',dict(joined_symbols=len(sources),joined_rows=row_count,decisions=69,raw_prices_rescaled=False,new_data_requests=0))


if __name__=='__main__':
    main()
