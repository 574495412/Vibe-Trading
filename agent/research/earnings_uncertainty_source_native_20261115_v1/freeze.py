"""Freeze hypothesis and existing sources before any real lexical exposure."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PARENT = HERE.parent / 'company_finbert_text_native_20261112_v1'


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, value):
    Path(p).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def main():
    assert not (HERE / 'protocol.json').exists()
    assert '24 passed' in (HERE / 'tests_panel.log').read_text()
    old = read(HERE.parent / 'cs_spread_source_native_20261115_v1/protocol.json')
    parent = read(PARENT / 'validation_protocol.json')
    inputs = {k: old['inputs'][k] for k in ['baseline', 'labels', 'label_basis_receipt', 'peer_catalog', 'base_config']}
    for key, path in [('event_manifest', parent['event_manifest']), ('decision_clocks', parent['decision_clocks']),
                      ('capture_manifest', PARENT / 'capture_manifest.json'),
                      ('parent_seal', PARENT / 'evidence_manifest.json'),
                      ('capture_terminal', PARENT / 'runtime/capture_terminal.json'),
                      ('archive_terminal', PARENT / 'runtime/archive_terminal.json')]:
        inputs[key] = dict(path=str(Path(path)), sha256=sha(path))
    for entry in inputs.values():
        assert sha(entry['path']) == entry['sha256']
    sealed = read(inputs['parent_seal']['path'])['files']
    corpus = PARENT / 'runtime/corpus'
    source_hashes = {}
    for path in sorted(corpus.glob('*/*')):
        if not path.is_file():
            continue
        key = str(path)
        expected = sealed.get(key)
        assert expected and sha(path) == expected, key
        source_hashes[key] = expected
    save(HERE / 'existing_corpus_freeze.json', dict(files=source_hashes, matched_parent_seal=True,
         source_result_count=len(list(corpus.glob('*/result.json'))), new_source_requests=0))
    inputs['existing_corpus_freeze'] = dict(path=str(HERE / 'existing_corpus_freeze.json'), sha256=sha(HERE / 'existing_corpus_freeze.json'))
    save(HERE / 'news_attention_admission.json', dict(
        status='not_admitted_for_replication', candidate='Hillert/Jacobs/Mueller Media Makes Momentum',
        primary_metadata='https://madoc.bib.uni-mannheim.de/34089/',
        access='Public page returned bot challenge;full primary method not read or pinned',
        existing_feed='41of42 isolated daily1.0snapshots;not full formation-period company article coverage',
        missing=['continuous source coverage', 'dated issuer association', 'article relevance', 'full original method'],
        decision='Do not reinterpret daily snapshots as six-month media coverage;no factor/FA/account/bench',
        factor_calls=0, accounts=0, no_zero_news_imputation=True))
    protocol = dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        head=subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
        before_real_lexical_exposures=True, factor_id='core_neg_earnings_uncertainty',
        source_url='https://github.com/quanteda/quanteda.sentiment/tree/90838a5600a91658d944d2f0e7d6de003818afcc',
        source_definition='LM2014 exact297uncertainty terms;all source categories/hash checked;ASCII token occurrence fraction',
        local_direction=-1, direction_is_local_hypothesis_not_source_return_claim=True,
        corpus_scope='Original selected8K2.02 EX99.1 first64eligible sentences,unchanged cleaning and event selection',
        no_new_text_or_financial_source_requests=True,
        source_differences=['LM2011 full10K dictionary is not this earnings-excerpt/monthly return rule',
                           'No contextual negation/stemming/LLM;word occurrence is not semantic outcome risk',
                           'Same original filing events,not independent continuous media coverage',
                           'Git date and current archived originals do not authenticate historical first-seen'],
        inputs=inputs, baseline_runs=old['baseline_runs'],
        gate=old['gate'], target=old['target'], no_rescue=old['no_rescue'],
        conditional_strategy=old['conditional_strategy'],
        predictive_calls='3raw+3same-availabilitybaseline,all42/first21/last21;conditional combination only after raw gates',
        labels='Corrected nominal next-month price returns excluding cash dividends;not old mislabeled total-return file',
        hypothesis='Lower excerpt uncertainty may avoid firm-specific information risk and improve existing rankings;unproven',
        baseline_contract='USD10000/fixed2022US495/2023Apr3-2026Sep30/no leverage/whole shares/original settlement and costs/all cash dividends excluded',
        independent_OOS=False, prior_failure_reuse=False, native_accounts=0, orders=0, services_changed=False)
    save(HERE / 'protocol.json', protocol)
    owners = [ROOT / s for s in ['agent/backtest/loaders/earnings_uncertainty.py',
        'agent/backtest/loaders/earnings_uncertainty.md', 'agent/src/factors/zoo/core/neg_earnings_uncertainty.py',
        'agent/tests/test_earnings_uncertainty.py', 'agent/tests/factors/test_core_registry.py',
        'agent/src/factors/registry.py', 'agent/src/factors/factor_analysis_core.py',
        'agent/src/tools/factor_analysis_tool.py', 'agent/src/tools/sdm_register_tool.py',
        'agent/src/skills/factor-research/SKILL.md', 'agent/src/skills/event-driven/SKILL.md',
        'agent/src/skills/strategy-dev-manager/SKILL.md']]
    owners += list(HERE.glob('*.py')) + [HERE / 'source_receipts.json', HERE / 'protocol.json', HERE / 'tests_panel.log']
    owners += [x for x in (HERE / 'references').iterdir() if x.is_file()]
    owners += [ROOT / s for s in ['agent/backtest/loaders/sec_earnings_text.py', 'agent/backtest/loaders/source_archive.py']]
    catalog = read(inputs['peer_catalog']['path'])
    names = {r['peer'] for k in ['compared', 'skipped'] for r in catalog[k]}
    owners += [Path(n) for n in names if Path(n).is_file()]
    owners += [HERE.parent / n for n in [
        'company_finbert_text_native_20261112_v1/runtime/inputs_recent/core_earnings_text_tone.csv',
        'cs_spread_source_native_20261115_v1/runtime/raw.csv',
        'dollar_volume_source_native_20261115_v1/runtime_v3/raw.csv',
        'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz',
        'qlib_xgboost_source_native_20261113_v1/runtime/features/baseline.csv',
        'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv']
        if (HERE.parent / n).is_file()]
    save(HERE / 'implementation_freeze.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
         before_real_lexical_exposures=True, files={str(p): sha(p) for p in owners}))
    print('FROZEN', sha(HERE / 'protocol.json'), 'existing_corpus_files', len(source_hashes), flush=True)


if __name__ == '__main__':
    main()
