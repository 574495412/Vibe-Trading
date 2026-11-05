"""Independent pair-count/rational verification; does not import target builders."""
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR
from fractions import Fraction
from pathlib import Path
from zoneinfo import ZoneInfo
import exchange_calendars as xcals
import pandas as pd

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def independent_ranks(values, sectors, factors, minimum):
    eligible = {c: v for c, v in values.items() if all(v[k] is not None for k in factors)}
    counts = Counter(sectors[c] for c in eligible)
    eligible = {c: v for c, v in eligible.items() if counts[sectors[c]] >= minimum}
    result = {k: {} for k in factors}
    for cik, vals in eligible.items():
        peers = [v for c, v in eligible.items() if sectors[c] == sectors[cik]]
        for k in factors:
            x = Decimal(str(vals[k]))
            # Average rank = lower count + (equal count + 1)/2.
            lower = sum(Decimal(str(v[k])) < x for v in peers)
            equal = sum(Decimal(str(v[k])) == x for v in peers)
            result[k][cik] = Fraction(2 * lower + equal + 1, 2 * (len(peers) + 1))
    return result, set(eligible), dict(counts)


def run():
    protocol = read(HERE / 'protocol.json')
    seal = read(HERE / 'formation_v2/seal.json')
    assert digest(HERE / 'protocol.json') == seal['protocol_sha256']
    assert digest(HERE / 'formation_v2.py') == seal['code_sha256']
    assert digest(HERE / 'formation_v2/decisions.json') == seal['decisions_sha256']
    for path, expected in protocol['sources'].items():
        assert digest(path) == expected, path
    features = read(HERE.parent / 'broad_factor_inputs_20261105_v1/features.json')
    decisions = read(HERE / 'formation_v2/decisions.json')
    lifecycle = {x['symbol']: x for x in read(HERE.parent / 'broad_security_lifecycle_20261105_v1/lifecycle_events.json')['events']}
    members, sectors = protocol['issuer_members'], protocol['issuer_sectors']
    symbols = sorted([s for group in members.values() for s in group] + protocol['unlinked_labels_retained'] + ['SPY', 'QQQ'])
    factors = protocol['normalization']['common_mask']
    cal = xcals.get_calendar('XNYS', start='2022-12-01', end='2026-10-02').schedule
    counts = Counter()
    assert len(decisions) == 45 and set(decisions) == set(features)
    for day, row in decisions.items():
        asof = datetime.fromisoformat(row['asof'])
        session = pd.Timestamp(day)
        next_session = cal.index[cal.index.get_loc(session) + 1]
        assert pd.Timestamp(asof) == cal.loc[session, 'close'] + pd.Timedelta(minutes=5)
        assert pd.Timestamp(row['execute_at']) == cal.loc[next_session, 'open']
        assert row['execution_session'] == str(next_session.date())
        states = row['historical_issuer_states']
        assert set(states) == set(members) | {'UNLINKED:FRC', 'UNLINKED:SBNY'}
        active = {}
        for cik, classes in members.items():
            term = []
            for s in classes:
                e = lifecycle.get(s)
                if e and e['old_common_terminates'] and e['effective_date'] <= asof.astimezone(ZoneInfo('America/New_York')).date().isoformat():
                    stamp = e['source'].get('research_available_at_with_one_hour_lag')
                    if stamp and datetime.fromisoformat(stamp) <= asof:
                        term.append(e)
            assert len(term) in (0, len(classes))
            reason = None if not term else ('successor_financial_context_not_linked' if any(e['kind'] == 'HOLDING_COMPANY_SUCCESSION' for e in term) else 'old_common_terminated_known_by_asof')
            original = features[day][cik]
            s = states[cik]
            assert s['lifecycle_exclusion'] == reason
            assert s['historical_symbols'] == sorted(classes) and s['sector'] == sectors[cik]
            assert s['accession'] == original['accession'] and s['source_state'] == original['source_state']
            assert s['raw_values'] == {k: original['values'][k] for k in factors}
            assert s['missing_common_factors'] == [k for k in factors if original['values'][k] is None]
            assert not s['tradeability_and_full_lifecycle_verified']
            if not term:
                active[cik] = original['values']
            counts['issuer_states'] += 1
        for key in ['UNLINKED:FRC', 'UNLINKED:SBNY']:
            s = states[key]
            assert not s['common_rank_eligible'] and not s['Q_own_mask_eligible']
            assert all(v is None for v in s['raw_values'].values())
            counts['unlinked_unknown_states_retained'] += 1
        ranks, common, refs = independent_ranks(active, sectors, factors, 10)
        q, q_known, qrefs = independent_ranks(active, sectors, ['Q'], 10)
        assert common == set(row['common_rank_eligible_issuers'])
        assert q_known == set(row['Q_own_mask_eligible_issuers'])
        assert refs == row['industry_reference_counts'] and qrefs == row['Q_industry_reference_counts']
        assert {k: {c: Fraction(x) for c, x in v.items()} for k, v in row['common_percentiles'].items()} == ranks
        assert {c: Fraction(v) for c, v in row['Q_own_mask_percentiles'].items()} == q['Q']
        for cik in members:
            assert states[cik]['common_rank_eligible'] == (cik in common)
            assert states[cik]['Q_own_mask_eligible'] == (cik in q_known)
        expected = {k + '_only_common': ranks[k] for k in factors}
        expected['Q_only_all_known'] = q['Q']
        for name, spec in protocol['candidates'].items():
            expected[name] = {c: sum((Fraction(w) * ranks[k][c] for k, w in spec['components'].items()), Fraction(0)) for c in common}
            assert {c: Fraction(v) for c, v in row['allocations'][name]['scores'].items()} == expected[name]
        gross = Decimal(min(50, len(common))) / 50
        for name, allocation in row['allocations'].items():
            weights = dict.fromkeys(symbols, Decimal(0))
            if name in expected:
                ordered = sorted(expected[name], key=lambda c: (-expected[name][c], c))
                assert allocation['ranking'] == ordered
                assert allocation['selected_issuers'] == ordered[:50]
                for c in ordered[:50]:
                    for s in members[c]:
                        weights[s] = Decimal('0.02') / len(members[c])
            elif name == 'equal_weight_common':
                assert allocation['selected_issuers'] == sorted(common)
                for c in common:
                    for s in members[c]:
                        weights[s] = (gross / len(common) / len(members[c])).quantize(Decimal('1e-18'), rounding=ROUND_FLOOR)
            else:
                assert name in ['SPY_matched_target_gross', 'SPY_full_monthly', 'QQQ_full_monthly']
                weights['QQQ' if name.startswith('QQQ') else 'SPY'] = gross if name == 'SPY_matched_target_gross' else Decimal(1)
            assert {s: Decimal(w) for s, w in allocation['weights'].items()} == weights
            assert Decimal(allocation['target_gross']) == sum(weights.values()) <= 1
            counts['target_vectors'] += 1
            counts['security_weights'] += len(weights)
        counts['exact_factor_ranks'] += sum(map(len, ranks.values())) + len(q['Q'])
    output = {'status': 'PASS', 'verified_at_utc': datetime.now(timezone.utc).isoformat(),
        'method': 'Independent pair counts and rational arithmetic; no target builder imports',
        'counts': dict(counts), 'decisions_sha256': seal['decisions_sha256'],
        'verification_code_sha256': digest(__file__), 'economic_returns_computed': False,
        'orders_enabled': False}
    with (HERE / 'formation_v2/independent_verification.json').open('x') as handle:
        json.dump(output, handle, indent=2, sort_keys=True)
    print(output)


if __name__ == '__main__':
    run()
