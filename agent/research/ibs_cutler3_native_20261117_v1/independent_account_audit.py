"""Read-only checks of actual native requests, fills, custody and cash journals.

No strategy is rerun and no alternative NAV/zero-fee account is constructed.
The scalar arithmetic below reconciles only transactions that actually filled.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
import yaml


HERE = Path(__file__).resolve().parent
FIELDS = ['open', 'high', 'low', 'close', 'volume', 'ibs_rsi', 'ibs_latch',
          'ibs_ibs', 'ibs_active', 'ibs_priority']
TOL = 2e-7


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def near(a, b, context):
    assert math.isfinite(float(a)) and math.isfinite(float(b)), context
    assert abs(a-b) <= TOL, (context, a, b)


def load_inputs(rows):
    bridges = [yaml.safe_load((Path(r['run_dir'])/'data_bridge.yaml').read_text())
               for r in rows]
    assert all(b == bridges[0] for b in bridges)
    equity = pd.read_csv(Path(rows[0]['run_dir'])/'artifacts/equity.csv',
                         index_col=0, parse_dates=True)
    dates = pd.DatetimeIndex([pd.Timestamp('2023-03-31'), *equity.index])
    frames = {}
    for source in bridges[0]['sources']:
        # These are the native loader's recorded values. Reading the prepared
        # CSV with a different parser can differ by one ULP in diagnostics.
        frame = pd.read_csv(Path(rows[0]['run_dir'])/'artifacts'/('ohlcv_'+source['symbol']+'.csv'), index_col=0, parse_dates=True,
                            float_precision='round_trip')
        frames[source['symbol']] = frame.reindex(dates)[FIELDS]
    symbols = sorted(frames)
    arrays = {field: np.column_stack([frames[s][field].to_numpy() for s in symbols])
              for field in FIELDS}
    return dates, symbols, arrays


def audit(row, dates, symbols, arrays, db):
    run = Path(row['run_dir']); art = run/'artifacts'; cfg = read(run/'config.json')
    policy = row['policy']; filtered = policy == 'ibs_filtered'
    assert policy in {'ibs_filtered', 'rsi_only'}
    assert read(run/'state.json')['status'] == 'success'
    receipt = read(run/'backtest_tool_receipt.json')
    assert receipt['status'] == 'ok' and receipt['bench_record']['status'] == 'recorded'
    benches = db.execute('SELECT * FROM bench_history WHERE artifact_id=?',
                         (cfg['artifact_id'],)).fetchall()
    assert len(benches) == 1 and benches[0]['bench_type'] == 'initial'
    assert benches[0]['run_dir'] == str(run)
    assert [dict(b) for b in benches] == read(run/'bench_readback.json')
    assert cfg['us_cash_account'] and cfg['us_whole_shares'] and cfg['us_cash_day_orders']
    assert cfg['leverage'] == 1 and cfg['position_adjustment'] == 'hold'
    assert 'rebalance_mask' not in cfg and not cfg.get('us_cash_day_units', False)
    expected_scale = 1 if row['cost'] == 'standard' else 2
    near(cfg['us_commission'], .003*expected_scale, 'frozen commission')
    near(cfg['us_minimum_fee'], 1.*expected_scale, 'frozen minimum fee')
    near(cfg['slippage_us'], .001*expected_scale, 'frozen slippage')
    card = read(run/'run_card.json')
    warning_text = json.dumps(card)

    equity = pd.read_csv(art/'equity.csv', index_col=0, parse_dates=True,
                         float_precision='round_trip')
    positions = pd.read_csv(art/'positions.csv', index_col=0, parse_dates=True,
                            float_precision='round_trip')
    targets = pd.read_csv(art/'target_positions.csv', index_col=0,
                          float_precision='round_trip')
    assert len(equity) == 877 and equity.index.equals(dates[1:])
    assert str(equity.index[-1].date()) == '2026-09-30'
    assert not targets.to_numpy().any()  # Compatibility panel does not drive fills.
    assert positions.index.equals(equity.index)
    assert (positions.to_numpy() >= 0).all()
    journal = read(art/'cash_day_orders.json')
    plans = {j['date']: j for j in journal if j['event'] == 'plan'}
    assert len(plans) == 877 and list(plans) == list(dates[:-1].strftime('%Y-%m-%d'))
    orders = {o['id']: o for p in plans.values() for o in p['orders']}
    assert len(orders) == sum(len(p['orders']) for p in plans.values())
    resolutions = {j['first_fill_index']: j for j in journal if j.get('fill_count') == 1}
    assert all(j.get('fill_count', 0) in (0, 1) for j in journal)
    fills = [json.loads(line) for line in (art/'fills.jsonl').read_text().splitlines()]
    by_day = defaultdict(list)
    for i, fill in enumerate(fills):
        by_day[fill['timestamp'][:10]].append((i, fill))
    action_days = defaultdict(list)
    for action in read(art/'corporate_action_journal.json'):
        action_days[action['processed_session']].append(action)
    cash_days = {j['date']: j for j in read(art/'cash_account_journal.json')}
    receivables = read(art/'cash_receivables.json')
    settlement = pd.DatetimeIndex(cfg['us_settlement_dates'])
    symbol_index = {s: i for i, s in enumerate(symbols)}
    date_index = {str(d.date()): i for i, d in enumerate(dates)}
    book = {}  # Actual-fill custody reconciliation only, never a hypothetical account.
    cash = float(cfg['initial_cash'])
    sale_claims = []
    fee_sum = slippage_sum = notional_sum = 0.
    fees_error = slip_error = cash_error = nav_error = positions_error = 0.
    request_checks = survivor_checks = entry_rsi_middle = cash_fit_reductions = 0
    min_fee_count = source_fill_checks = 0
    split_checks = []; lock_checks = Counter(); max_names = 0
    holding_bars = []; plan_cash_error = 0.

    def unavailable(day):
        return sum(amount for pay, amount in sale_claims if day <= pay)

    def transact(index, fill, day, row_index):
        nonlocal cash, fee_sum, slippage_sum, notional_sum, fees_error, slip_error
        nonlocal min_fee_count, source_fill_checks, cash_fit_reductions
        symbol = fill['symbol']; qty = float(fill['signed_quantity'])
        assert qty != 0 and qty.is_integer(), (day, symbol, 'whole shares')
        terminal = fill['reason'] == 'end_of_backtest'
        side = 1 if qty > 0 else -1
        raw = float(arrays['close' if terminal else 'open'][row_index, symbol_index[symbol]])
        expected_price = raw*(1+side*cfg['slippage_us'])
        expected_fee = max(abs(qty)*fill['execution_price']*cfg['us_commission'], cfg['us_minimum_fee'])
        slip_error = max(slip_error, abs(fill['execution_price']-expected_price))
        fees_error = max(fees_error, abs(fill['fee']-expected_fee))
        near(fill['execution_price'], expected_price, (day, symbol, 'actual market fill'))
        near(fill['fee'], expected_fee, (day, symbol, 'actual commission'))
        near(fill['notional'], abs(qty)*fill['execution_price'], 'fill notional')
        near(fill['margin'], fill['notional'], 'unlevered native fill margin')
        fee_sum += fill['fee']; notional_sum += fill['notional']
        slippage_sum += abs(qty)*abs(fill['execution_price']-raw)
        min_fee_count += abs(fill['fee']-cfg['us_minimum_fee']) < 1e-9
        if not terminal:
            resolution = resolutions[index]; order = resolution['order']
            assert resolution['status'] == 'filled' and order['symbol'] == symbol
            observed = order['observed_at'][:10]
            assert date_index[observed] == row_index-1, (day, symbol, 'next master session')
            assert pd.Timestamp(observed) < pd.Timestamp(day)
            assert order['kind'] == ('buy_open' if side == 1 else 'sell_open')
            source_fill_checks += 1
        if side == 1:
            assert symbol not in book and fill['action'] == 'open'
            assert fill['notional']+fill['fee'] <= cash-unavailable(day)+TOL
            assert qty <= order['quantity']
            assert qty <= math.floor(order['cash_budget']/fill['execution_price'])
            cash_fit_reductions += qty < min(order['quantity'], math.floor(order['cash_budget']/fill['execution_price']))
            book[symbol] = dict(quantity=int(qty), campaign_id=order['id'], entry_index=row_index)
            cash -= fill['notional']+fill['fee']
        else:
            assert symbol in book and fill['action'] == 'close'
            assert -qty == book[symbol]['quantity'], (day, symbol, 'full actual campaign exit')
            if not terminal: assert order['campaign_id'] == book[symbol]['campaign_id']
            holding_bars.append(row_index-book[symbol]['entry_index'])
            del book[symbol]
            amount = fill['notional']-fill['fee']
            lag = 2 if day < '2024-05-28' else 1
            pay = str(settlement[settlement > pd.Timestamp(day)][lag-1].date())
            actual = receivables[len(sale_claims)]
            assert actual['kind'] == 'sale' and actual['symbol'] == symbol and actual['date'] == pay
            near(actual['amount'], amount, 'actual sale receivable')
            sale_claims.append((pay, amount)); cash += amount
            lock_checks['T_plus_'+str(lag)] += 1

    for row_index, timestamp in enumerate(dates):
        day = str(timestamp.date())
        for action in action_days[day]:
            if not action['held_size']:
                assert action['symbol'] not in book
                continue
            symbol = action['symbol']
            near(book[symbol]['quantity'], action['held_size'], 'actual action custody')
            assert action['kind'] == 'split', 'Unexpected held event requires explicit diagnostic support'
            quantity = book[symbol]['quantity']*action['ratio']
            assert float(quantity).is_integer()
            book[symbol]['quantity'] = int(quantity)
            rebases = [j for j in journal if j['event'] == 'split_rebase' and j['date'] == day and j['symbol'] == symbol]
            assert len(rebases) == 1 and rebases[0]['actual_quantity'] == quantity
            split_checks.append(dict(date=day, symbol=symbol, quantity=quantity))
        intraday = [(i, f) for i, f in by_day[day] if f['reason'] != 'end_of_backtest']
        terminal = [(i, f) for i, f in by_day[day] if f['reason'] == 'end_of_backtest']
        assert not terminal or timestamp == dates[-1]
        seen_buy = False
        for index, fill in intraday:
            seen_buy |= fill['signed_quantity'] > 0
            assert not (seen_buy and fill['signed_quantity'] < 0), 'Open sales must precede open buys'
            transact(index, fill, day, row_index)
        if row_index:
            native_cash = cash_days[day]
            cash_error = max(cash_error, abs(native_cash['capital_including_claims']-cash))
            near(native_cash['capital_including_claims'], cash, 'actual preterminal cash journal')
            near(native_cash['unavailable_claims'], unavailable(day), 'actual inclusive settlement lock')
            near(native_cash['available_cash'], cash-unavailable(day), 'actual settled available cash')
            assert native_cash['available_cash'] >= -TOL
        for index, fill in terminal:
            transact(index, fill, day, row_index)
        if row_index:
            observed_nav = cash+sum(p['quantity']*arrays['close'][row_index, symbol_index[s]] for s, p in book.items())
            nav_error = max(nav_error, abs(observed_nav-equity.at[timestamp, 'equity']))
            near(observed_nav, equity.at[timestamp, 'equity'], 'actual fills/cash/close mark reconciliation')
            for symbol in symbols:
                actual_weight = positions.at[timestamp, symbol]
                expected_weight = (book[symbol]['quantity']*arrays['close'][row_index, symbol_index[symbol]]/observed_nav) if symbol in book else 0.
                positions_error = max(positions_error, abs(actual_weight-expected_weight))
                near(actual_weight, expected_weight, 'actual position snapshot')
            max_names = max(max_names, len(book)); assert len(book) <= 10
        if day not in plans:
            assert row_index == len(dates)-1
            continue
        plan = plans[day]
        near(plan['equity'], cash+sum(p['quantity']*arrays['close'][row_index, symbol_index[s]] for s, p in book.items()), 'native planner close NAV')
        plan_cash_error = max(plan_cash_error, abs(plan['available_cash']-(cash-unavailable(day))))
        near(plan['available_cash'], cash-unavailable(day), 'native planner settled cash')
        expected = []; survivors = 0
        for symbol, lot in sorted(book.items()):
            col = symbol_index[symbol]
            rsi = arrays['ibs_rsi'][row_index, col]; latch = arrays['ibs_latch'][row_index, col]
            assert np.isfinite(rsi) and latch in (0., 1.)
            exit_position = latch == 0.
            if filtered and latch == 1.:
                ibs = arrays['ibs_ibs'][row_index, col]; assert np.isfinite(ibs)
                exit_position = ibs > .5
            if exit_position:
                expected.append(dict(id=f'{day}:{symbol}:sell_open', kind='sell_open', symbol=symbol,
                    quantity=lot['quantity'], campaign_id=lot['campaign_id']))
            else:
                survivors += 1; survivor_checks += 1
        candidates = []
        for col, symbol in enumerate(symbols):
            if symbol in book: continue
            rsi, latch, ibs, priority, close = [arrays[field][row_index, col] for field in ['ibs_rsi','ibs_latch','ibs_ibs','ibs_priority','close']]
            if (latch != 1. or not np.isfinite(rsi) or not np.isfinite(priority)
                    or not np.isfinite(close) or close <= 0): continue
            if filtered and (not np.isfinite(ibs) or ibs > .5): continue
            candidates.append((symbol, priority, close, rsi, ibs))
        candidates.sort(key=lambda x: (-x[1], x[0]))
        for symbol, priority, close, rsi, ibs in candidates[:10-survivors]:
            budget = .1*plan['equity']; quantity = math.floor(budget/close)
            if quantity < 1: continue
            metadata = dict(source_decision=day, source_policy=policy, source_rsi=rsi,
                source_latch=1., source_priority=priority, reference_close=close)
            if np.isfinite(ibs): metadata['source_ibs'] = ibs
            expected.append(dict(id=f'{day}:{symbol}:buy_open',kind='buy_open',symbol=symbol,
                quantity=quantity,cash_budget=budget,metadata=metadata,unit_price_fields=['reference_close']))
            entry_rsi_middle += 10 <= rsi <= 40
        assert len(expected) == len(plan['orders']), (day, 'request count')
        for actual, wanted in zip(plan['orders'], expected, strict=True):
            assert actual == dict(wanted, observed_at=timestamp.isoformat()), (day, actual, wanted)
            request_checks += 1
    assert not book and len(sale_claims) == len(receivables)
    assert source_fill_checks == len(resolutions)
    campaigns = read(art/'campaigns.json')
    assert campaigns['metrics']['campaign_evidence_complete'] == 1
    assert campaigns['metrics']['open_campaign_count'] == 0
    gross = sum(c['gross_pnl'] for c in campaigns['campaigns'])
    native_net = float(equity.iloc[-1].equity)-cfg['initial_cash']
    near(gross-fee_sum, native_net, 'native closed campaign cost attribution')
    near(sum(c['fees'] for c in campaigns['campaigns']), fee_sum, 'campaign/fill fees')
    nav = np.r_[cfg['initial_cash'], equity.equity.to_numpy()]
    cagr = (nav[-1]/nav[0])**(365.25/(equity.index[-1]-equity.index[0]).days)-1
    dd = (nav/np.maximum.accumulate(nav)-1).min()
    near(cagr, row['calendar_cagr'], 'native calendar CAGR readback')
    near(dd, row['max_drawdown'], 'native maximum drawdown readback')
    return dict(case=row['key'], run_dir=str(run), native_state='success', actual_initial_benches=1,
        calendar_cagr=cagr,max_drawdown=dd,final_native_equity=nav[-1],native_net_pnl=native_net,
        native_plans_checked=len(plans),native_order_requests_checked=request_checks,
        native_fills_checked=len(fills),source_next_open_fills_checked=source_fill_checks,
        survivor_day_checks=survivor_checks,max_actual_names=max_names,
        requested_reentries_or_entries_with_RSI_10_to_40=int(entry_rsi_middle),
        actual_campaigns=len(campaigns['campaigns']),actual_mean_holding_bars=float(np.mean(holding_bars)),
        explicit_native_fees=fee_sum,same_filled_quantities_adverse_slippage_dollars=slippage_sum,
        actual_gross_pnl_after_slippage_before_explicit_fees=gross,
        same_fills_raw_price_attribution=gross+slippage_sum,
        same_fills_attribution_limit='Dollar attribution of actual fills only;not a zero-fee/slippage rerun,NAV or CAGR;fee changes can change future fills/cash/positions',
        explicit_fees_divided_by_native_net_loss=fee_sum/abs(native_net),
        gross_actual_filled_notional=notional_sum,minimum_fee_fill_count=min_fee_count,
        actual_cash_fit_reductions=cash_fit_reductions,actual_sale_receivable_checks=dict(lock_checks),
        native_resolution_counts=dict(Counter(j['status'] for j in journal if j['event']=='resolve')),
        actual_split_rebases=split_checks,max_fee_error=fees_error,max_slippage_error=slip_error,
        max_native_cash_reconciliation_error=cash_error,max_native_NAV_reconciliation_error=nav_error,
        max_native_positions_weight_error=positions_error,max_planner_available_cash_error=plan_cash_error,
        config_unknown_warnings_present='unknown' in warning_text.lower(),
        actual_cash_contract_evidence='Every actual buy checked against settled native cash;every sale receivable matched T+2/T+1 due date;every cash journal lock uses inclusive due-day release;native NAV only',
        no_policy_request_or_execution_mismatch_detected=True,
        inspected_artifact_sha256={name:sha(art/name) for name in ['cash_day_orders.json','fills.jsonl','positions.csv','equity.csv','cash_account_journal.json','cash_receivables.json','campaigns.json']})


def main():
    frozen = read(HERE/'execution_freeze.json')
    for path, digest in frozen['owners'].items(): assert sha(path) == digest, path
    for path, digest in frozen['prepared_quote_files'].items(): assert sha(path) == digest, path
    rows = [r for r in read(HERE/'native_progress.json') if r.get('complete') and r['policy'] != 'baseline']
    assert rows
    dates, symbols, arrays = load_inputs(rows)
    with sqlite3.connect((HERE/'runtime/accounts/strategy_store.db').as_uri()+'?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        results = [audit(row, dates, symbols, arrays, db) for row in rows]
    for path, digest in frozen['owners'].items(): assert sha(path) == digest, path
    output = dict(audited_at=datetime.now(timezone.utc).isoformat(),status='passed',
        accounts_checked=len(results),audits=results,read_only_native_audit=True,
        no_strategy_or_owner_or_protocol_or_input_changes=True,no_counterfactual_account=True,
        code_sha256=sha(__file__),
        audit_initial_attempts=[dict(status='failed',reason='Prepared CSV round_trip parser differed by one ULP from native loader values at2023-04-03 priority/IBS;strict dictionary equality rejected it',resolution='Read native recorded OHLCV/feature artifacts exactly;no strategy,account or source data changed'),
            dict(status='failed_at_report_serialization_after_all_account_checks',reason='NumPy int64 request count is not JSON serializable',resolution='Explicitly cast count to Python int;no strategy,account or source data changed')])
    (HERE/'independent_account_audit.json').write_text(json.dumps(output,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print('IBS_INDEPENDENT_ACTUAL_ACCOUNT_AUDIT_PASS',len(results))
    for result in results:
        print(result['case'],'fills',result['native_fills_checked'],'fees',round(result['explicit_native_fees'],2),
              'native_net',round(result['native_net_pnl'],2),'request_checks',result['native_order_requests_checked'])


if __name__ == '__main__':
    main()
