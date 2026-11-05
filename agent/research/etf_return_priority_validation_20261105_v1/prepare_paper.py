"""Freeze the authorized independent paper cohort after native validation."""
from pathlib import Path
import json
import sys

import exchange_calendars as xcals
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from ..cross_market_promotion_20261104.paper_store import Store, immutable_json
from .forward import HERE, RUNTIME
from .forward_sources import now, read, sha, SYMBOLS


def build_calendar():
    if xcals.__version__ != '4.13.2':
        raise ValueError('Explicit calendar version required')
    schedule = xcals.get_calendar('XNYS', start='2026-11-05', end='2031-01-31').schedule
    bank_holidays = set(USFederalHolidayCalendar().holidays('2026-11-05', '2031-01-31'))
    bank_days = [d for d in schedule.index if d not in bank_holidays]
    result = {}
    for date, row in schedule.loc[:'2030-12-31'].iterrows():
        following_bank = next(d for d in bank_days if d > date)
        result[str(date.date())] = {'open': row['open'].isoformat(), 'close': row['close'].isoformat(),
                                  'settlement_session': str(following_bank.date())}
    return result


def main():
    native = read(HERE / 'native_execution/summary.json')
    if native['status'] != 'PASS_ALL_NATIVE_ETF_PARITY' or len(native['accounts']) != 10 or native['failures']:
        raise ValueError('All native candidate and control accounts must pass')
    review = read(HERE / 'mandate_review.json')
    if review['candidates_passing_historical_mandate'] != ['quality_momentum']:
        raise ValueError('Unexpected candidate admission')
    protected = read(HERE / 'protected_before.json')['files']
    if not all(sha(p) == h for p, h in protected.items()):
        raise ValueError('Existing protected sources changed')
    if (HERE / 'paper_protocol.json').exists() or RUNTIME.exists():
        raise ValueError('Paper cohort already registered; never reset an account')
    calendar = build_calendar()
    immutable_json(HERE / 'paper_calendar.json', calendar)
    dates = sorted(calendar)
    first = next(d for i, d in enumerate(dates[:-1]) if d[:7] != dates[i + 1][:7])
    following = dates[dates.index(first) + 1]
    assert (first, following) == ('2026-11-30', '2026-12-01')
    accounts = {
        'quality_momentum': {'role': 'ADMITTED_CANDIDATE', 'weights': {'QUAL': '.5', 'MTUM': '.5'}},
        'SPY_monthly': {'role': 'BENCHMARK_CONTROL', 'weights': {'SPY': '1'}},
        'QQQ_monthly': {'role': 'OPPORTUNITY_COST_CONTROL_NOT_DD35_ADMISSION', 'weights': {'QQQ': '1'}},
        'QUAL_monthly': {'role': 'COMPONENT_CONTROL', 'weights': {'QUAL': '1'}},
        'MTUM_monthly': {'role': 'STRONGER_RETURN_COMPONENT_CONTROL', 'weights': {'MTUM': '1'}},
    }
    paths = [HERE / name for name in ['forward.py', 'forward_sources.py', 'native_replay.py', 'register.py',
        'protocol.json', 'mandate_review.json', 'native_execution/summary.json', 'paper_calendar.json']]
    paths += [HERE.parent / 'cross_market_promotion_20261104' / name
              for name in ['paper_ledger.py', 'paper_store.py', 'observer_supervisor.py']]
    paths += [HERE.parents[1] / 'src/tools/paper_trade/order_lifecycle.py',
              HERE.parent / 'factor_etf_combinations_20261105_v1/extract_issuer.py',
              HERE.parent / 'factor_etf_combinations_20261105_v1/run.py',
              HERE.parent / 'factor_etf_combinations_20261105_v1/capture_extra/split_notice.pdf']
    created = now()
    plan = {
        'registered_at_utc': created, 'admission': 'ADMITTED_INDEPENDENT_MODEL_PAPER',
        'authority': 'Explicit historical costed holdout plus execution validation authorization; explicit return-priority and historical drawdown35 mandate.',
        'historical_user_mandate_pass': True, 'native_execution_parity_pass': True,
        'user_reply_question_id': 'call_1edc766044b14e5d9dda9dbb9e941acd:0',
        'original_balanced_rejection_preserved': True, 'retrospective_mandate_change_disclosed': True,
        'accounts': accounts, 'capital_per_separate_account_USD': '100000', 'pool_accounts': False,
        'first_decision_session': first, 'first_execution_session': following,
        'decision': 'Unchanged fixed monthly weights at completed XNYS month-end; actual source capture and target persistence strictly before next session open. No immediate or backdated initial trade.',
        'execution': read(HERE / 'protocol.json')['fill_allocation'],
        'costs': {'fee_bps': 30, 'slippage_bps': 10, 'minimum_fee': 1, 'dividend_withholding': '.3'},
        'settlement': 'T+1 eligible XNYS session excluding USFederalHolidayCalendar banking holidays; sale proceeds become modeled cash at settlement close; no same-day reuse.',
        'dividends': 'Issuer gross cash distribution, entitlement from prior holdings at ex-date open, fixed30percent deduction, payable at first XNYS close on/after issuer pay date. Model assumption, not customer tax or broker receipt.',
        'data': 'Immutable actual-time Yahoo daily OHLC/volume captures plus BlackRock, SSGA and Invesco distribution records. No adjusted-close signal or historical profit inheritance.',
        'unit_guard': 'QUAL/MTUM4:1Nov5split acknowledged before account creation; no preexisting positions. Initial and later completed-session close/issuerNAV ratio must be0.8-1.2. Additional splits stop for explicit adaptation. Same-day NAV availability may delay observation.',
        'clock': 'Financial results use recorded source data; actual recorded_at timestamps. Missing/late sessions with exposure stop for reconciliation. Cash-only gaps can be skipped and missed decisions reported without backfilled targets.',
        'drawdown': 'Historical35percent is admission criterion, not guaranteed future cap. Observed dailyclose drawdown above35 triggers an explicit status alert while frozen paper observation continues; no untested stop or retuning.',
        'review': 'Daily account, source-age, missing-session and cash/order checks; compare every completed month with all4controls. Preserve short losses and all outcomes. No automatic live promotion or profit threshold.',
        'runtime': 'Separate local supervisor process; requires machine/process online. This does not install login persistence or a broker connection.',
        'source_hashes': {str(p): sha(p) for p in paths}, 'protected_existing_files': protected,
        'new_strategy_hypotheses': 0, 'new_paper_candidate_accounts': 1, 'new_paper_control_accounts': 4,
        'orders_enabled': False, 'broker_authenticated': False, 'production_eligible': False,
        'registration_code_sha256': sha(__file__), 'calendar_version': xcals.__version__,
    }
    immutable_json(HERE / 'paper_protocol.json', plan)
    RUNTIME.mkdir()
    (RUNTIME / 'sessions').mkdir()
    for name in accounts:
        policy = {'id': 'etf_forward_' + name, 'mode': 'research_validation_paper', 'market': 'US',
                  'currency': 'USD', 'symbols': SYMBOLS, 'initial_cash': '100000', 'max_target_gross': '1',
                  'fee_bps': 30, 'slippage_bps': 10, 'minimum_fee': 1, 'created_at': created,
                  'orders_enabled': False, 'historical_recording_clock_is_simulated': False,
                  'paper_protocol_sha256': sha(HERE / 'paper_protocol.json'), 'broker_authenticated': False}
        with Store(RUNTIME / 'accounts' / name, policy) as store:
            assert store.ledger.cash == 100000 and not store.ledger.events and not store.ledger.fills
    config = {'mode': 'research_validation_only', 'orders_enabled': False, 'jobs': [{
        'id': 'etf_forward_daily', 'kind': 'local_paper',
        'argv': [sys.executable, '-m', 'research.etf_return_priority_validation_20261105_v1.forward'],
        'cwd': str(HERE.parents[1]), 'interval_seconds': 900, 'timeout_seconds': 300,
    }]}
    immutable_json(HERE / 'paper_supervisor.json', config)
    print(json.dumps({'admission': plan['admission'], 'accounts_created': 5, 'first_decision': first,
                      'first_execution': following, 'orders_enabled': False}))


if __name__ == '__main__':
    main()
