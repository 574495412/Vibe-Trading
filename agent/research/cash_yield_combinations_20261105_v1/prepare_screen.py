"""Reuse verified inputs and freeze the new ordinary-exchange halt constraint."""
from datetime import datetime, timezone
from .register import HERE, PREVIOUS, read, save, sha


def run():
    assert read(HERE / 'formation/verification.json')['status'].startswith('PASS')
    required = set(read(HERE / 'execution_requirements.json')['security_union'])
    dividends = read(PREVIOUS / 'dividend_inputs.json')
    assert required <= set(dividends['symbols'])
    assert {'CVX', 'FITB'} <= required
    for name in ['dividend_inputs.json', 'distribution_child_quotes.json', 'distribution_screen_amendment.json']:
        (HERE / name).symlink_to(PREVIOUS / name)
    old = read(PREVIOUS / 'screen_policy.json')
    sources = {**old['sources'], str(PREVIOUS / 'screen_completion.json'): sha(PREVIOUS / 'screen_completion.json')}
    for name in ['protocol.json', 'formation/decisions.json', 'formation/verification.json', 'execution_requirements.json',
                 'dividend_inputs.json', 'distribution_child_quotes.json', 'distribution_screen_amendment.json']:
        sources[str(HERE / name)] = sha(HERE / name)
    restriction = read(HERE / 'protocol.json')['known_new_buy_restrictions'][0]
    old.update(registered_at_utc=datetime.now(timezone.utc).isoformat(),
        role='FIRST_CASH_YIELD_COSTED_SCREEN_NOT_NATIVE_EXECUTION_OR_BROKER_PROOF',
        inherited_policy=str(PREVIOUS / 'screen_policy.json'), sources=sources,
        candidate_contract=str(HERE / 'protocol.json'), no_new_candidate_returns_viewed=True,
        hypotheses_or_targets_changed=False,
        ordinary_exchange_suspension={'symbol': 'SIVB', 'session': '2023-03-10',
            'screen_kind': 'UNSUPPORTED_EXCHANGE_SUSPENSION', 'source': restriction['source'],
            'meaning': 'Stop a held position or outstanding order at the actual venue halt rather than using later OTC quotes as ordinary-exchange fills. Target eligibility separately observes the later disclosure clock; no pre-halt exclusion or invented cash recovery.'})
    save(HERE / 'screen_policy.json', old)
    print({'required_securities': len(required), 'new_dividend_captures_needed': 0,
           'policy_sha256': sha(HERE / 'screen_policy.json')})


if __name__ == '__main__': run()
