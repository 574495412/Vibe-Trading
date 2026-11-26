"""Restore prior-close/next-open timing without changing frozen signal rules."""
from copy import deepcopy
from pathlib import Path
from common import HERE, read, save, sha


def main():
    prior = HERE / 'runtime/inputs_v3'
    target = HERE / 'runtime/inputs_v5'
    target.mkdir(parents=True, exist_ok=False)
    prep = deepcopy(read(prior / 'prepared.json'))
    protocol = read(HERE / 'protocol.json')
    changes = []
    for market, inputs in prep['markets'].items():
        cfg = read(inputs['base_config'])
        calendar = inputs['calendars']['21']
        load_start, evaluation_start = calendar['decisions'][0], protocol['markets'][market]['start']
        assert load_start < evaluation_start == calendar['executions'][0]
        assert not cfg.get('warmup_bars'), 'Use explicit evaluation clock, no second bar-count warmup'
        previous = {k: cfg.get(k) for k in ('start_date', 'evaluation_start_date')}
        cfg.update(start_date=load_start, evaluation_start_date=evaluation_start)
        path = target / market / 'base_config.json'
        save(path, cfg)
        inputs.update(base_config=str(path), base_config_sha256=sha(path))
        changes.append({'market': market, 'previous': previous, 'load_start': load_start, 'evaluation_start': evaluation_start,
                        'first_decision': load_start, 'first_execution': calendar['executions'][0]})
    save(target / 'protocol.json', protocol)
    # Immutable diagnostics remain the same economic observations.
    (target / 'factor_receipts.json').hardlink_to(prior / 'factor_receipts.json')
    prep['source_and_input_hashes'][str(Path(__file__))] = sha(Path(__file__))
    prep['source_and_input_hashes'][str(prior / 'prepared.json')] = sha(prior / 'prepared.json')
    save(target / 'prepared.json', prep)
    save(HERE / 'signal_clock_repair.json', {'changes': changes, 'primary_batch': 'accounts_v3',
         'economic_rules_changed': False, 'prior_accounts_excluded': 24,
         'required_verification': 'Every account: first/last NAV, independent complete target timing, cash/fills/NAV and actual bench'})
    print(changes, flush=True)


if __name__ == '__main__':
    main()
