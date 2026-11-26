"""Native lexical input -> Registry -> real factor_analysis; no account engine."""
from collections import Counter
from datetime import datetime, timezone
import copy
import os
from pathlib import Path

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from backtest.loaders.earnings_uncertainty import earnings_uncertainty_panel, load_lexicon
from src.factors.registry import Registry
from src.tools.factor_analysis_tool import FactorAnalysisTool
from freeze import HERE, PARENT, read, save, sha


def panel(path):
    return pd.read_csv(path, index_col=0, parse_dates=True, float_precision='round_trip')


def main():
    assert not (HERE / 'runtime').exists()
    protocol = read(HERE / 'protocol.json')
    frozen = read(HERE / 'implementation_freeze.json')['files']
    for name, digest in frozen.items():
        assert sha(name) == digest, name
    paths = {k: Path(v['path']) for k, v in protocol['inputs'].items()}
    for name, path in paths.items():
        assert sha(path) == protocol['inputs'][name]['sha256'], name
    for name, digest in read(paths['existing_corpus_freeze'])['files'].items():
        assert sha(name) == digest, name
    out = HERE / 'runtime'; out.mkdir()
    baseline, labels = [panel(paths[k]) for k in ['baseline', 'labels']]
    assert baseline.shape == (42, 495) and labels.index.equals(baseline.index) and labels.columns.equals(baseline.columns)
    originals = read(paths['event_manifest'])
    clocks = {day.strftime('%Y-%m-%d'): read(paths['decision_clocks'])[day.strftime('%Y-%m-%d')]['asof'] for day in baseline.index}
    cal = xcals.get_calendar('XNYS', start='2022-01-01', end='2027-12-31')
    for day, value in clocks.items():
        assert pd.Timestamp(value) == cal.session_close(pd.Timestamp(day)) + pd.Timedelta(minutes=5)
    source_results = {}; narratives = {}
    for event in read(paths['capture_manifest'])['events']:
        key = event['key']; folder = PARENT / 'runtime/corpus' / key
        result = read(folder / 'result.json'); assert result['event'] == event
        source_results[key] = result
        if result['status'] == 'text_ready':
            body = (folder / 'narrative.json').read_bytes()
            assert sha(folder / 'narrative.json') == result['narrative_sha256']
            narratives[key] = body
    assert len(source_results) == 7459 and len(narratives) == 5678
    lexicon = load_lexicon((HERE / 'references/LM2014.cat').read_bytes())
    prepared = earnings_uncertainty_panel(originals, source_results, narratives, lexicon,
                                          decision_clocks=clocks, symbols=list(baseline.columns))
    fraction = prepared['fraction']; fraction.to_csv(out / 'fraction.csv')
    save(out / 'snapshots.json', prepared['ledger'])
    save(out / 'source_coverage.json', dict(source_events=len(source_results),
        usable_excerpts=len(narratives), source_unknowns=1781,
        decision_cells=len(prepared['ledger']),
        reasons=dict(Counter(r['reason'] or 'admitted' for r in prepared['ledger'])),
        truncated_decision_cells=sum(bool(r.get('excerpt_truncated')) for r in prepared['ledger']),
        zero_fraction_cells=int(fraction.eq(0).sum().sum()),
        venue_clock_checks=len(clocks), no_new_source_requests=True))
    cutoff = '2024-12-31'
    prefix_clocks = {k: v for k, v in clocks.items() if k <= cutoff}
    changed_sources = copy.deepcopy(source_results); changed_narratives = narratives.copy(); changed = 0
    import hashlib, json
    for key, result in changed_sources.items():
        if result['status'] == 'text_ready' and pd.Timestamp(result['event']['known_at']) > pd.Timestamp('2025-01-01T00:00:00Z'):
            body = json.dumps(dict(sentences=['May may may may may.'], total_eligible_sentences=1, unknown_reason=None)).encode()
            result['narrative_sha256'] = hashlib.sha256(body).hexdigest(); result['sentences'] = 1
            changed_narratives[key] = body; changed += 1
    perturbed = earnings_uncertainty_panel(originals, changed_sources, changed_narratives, lexicon,
                       decision_clocks=prefix_clocks, symbols=list(baseline.columns))['fraction']
    retained_keys = {r['event']['key'] for r in source_results.values()
                     if pd.Timestamp(r['event']['known_at']) <= pd.Timestamp('2025-01-01T00:00:00Z')}
    prefix = earnings_uncertainty_panel(originals, {k: v for k, v in source_results.items() if k in retained_keys},
                {k: v for k, v in narratives.items() if k in retained_keys}, lexicon,
                decision_clocks=prefix_clocks, symbols=list(baseline.columns))['fraction']
    pd.testing.assert_frame_equal(fraction.loc[:cutoff], perturbed, check_exact=True)
    pd.testing.assert_frame_equal(fraction.loc[:cutoff], prefix, check_exact=True)
    save(out / 'prefix_checks.json', dict(actual_future_narratives_changed=changed,
         real_native_future_prefix_exact=True, native_truncated_source_prefix_exact=True,
         cells_checked=int(prefix.size), cutoff=cutoff, historical_first_seen_certified=False))
    registry = Registry(); meta = registry.get(protocol['factor_id']).meta
    save(out / 'registry_metadata.json', meta)
    raw = registry.compute(protocol['factor_id'], dict(close=baseline * 0 + 100,
                           earnings_uncertainty_fraction=fraction)).where(baseline.notna())
    raw.to_csv(out / 'raw.csv')
    matched = baseline.where(raw.notna()); matched.to_csv(out / 'matched_baseline.csv')
    catalog = read(paths['peer_catalog'])
    names = sorted({r['peer'] for k in ['compared', 'skipped'] for r in catalog[k]})
    names += [str(HERE.parent / n) for n in [
        'company_finbert_text_native_20261112_v1/runtime/inputs_recent/core_earnings_text_tone.csv',
        'cs_spread_source_native_20261115_v1/runtime/raw.csv',
        'dollar_volume_source_native_20261115_v1/runtime_v3/raw.csv'] if (HERE.parent / n).exists()]
    bundle = HERE.parent / 'qlib_xgboost_source_native_20261113_v1/runtime/features/features.npz'
    axes = panel(bundle.parent / 'baseline.csv')
    compared = []; skipped = []; peer_hashes = {}
    with np.load(bundle) as archive:
        for name in sorted(set(names)):
            if name.startswith('cached_Alpha158_model_input:'):
                peer = pd.DataFrame(archive[name.split(':', 1)[1]], index=axes.index, columns=axes.columns)
            elif Path(name).is_file():
                peer_hashes[name] = sha(name); peer = panel(name)
            else:
                skipped.append(dict(peer=name, reason='cache absent')); continue
            if not peer.index.is_unique:
                skipped.append(dict(peer=name, reason='duplicate dates')); continue
            peer = peer.reindex(index=raw.index, columns=raw.columns)
            support = (raw.notna() & peer.notna()).sum(axis=1)
            corr = raw.corrwith(peer, axis=1, method='pearson').where(support >= 30).dropna()
            if len(corr) < 20:
                skipped.append(dict(peer=name, reason='fewer20dates with30stocks')); continue
            compared.append(dict(peer=name, dates=len(corr), mean_abs_pearson=float(corr.abs().mean())))
    compared.sort(key=lambda r: -r['mean_abs_pearson'])
    duplicate = any(r['mean_abs_pearson'] > .99 for r in compared)
    save(out / 'deduplication.json', dict(compared=compared, skipped=skipped, duplicate=duplicate,
        peer_hashes=peer_hashes, virtual_bundle_sha256=sha(bundle), virtual_axes_sha256=sha(bundle.parent / 'baseline.csv'),
        scope='Available scoped cached panels,not all Registry definitions'))
    store = out / 'sdm'; store.mkdir()
    os.environ.update(VIBE_TRADING_HOME=str(store), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(store / 'strategy_store.db'),
                      VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE), VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    assert get_store().db_path.resolve() == (store / 'strategy_store.db').resolve()
    registered = read_result = __import__('json').loads(SdmRegisterTool().execute(
        artifact_type='factor', name=protocol['factor_id'] + '_' + HERE.name, universe='equity_us',
        source_url=protocol['source_url'], source_paper='LM2011 dictionary/quantedaLM2014;local direction not source return rule',
        formula_latex=meta['formula_latex'], theme=meta['theme'], columns_required=meta['columns_required'],
        decay_horizon=21, intended_use=protocol['hypothesis'], limitations=';'.join(protocol['source_differences'])))
    assert registered['status'] == 'ok' and registered['artifact']['decay_horizon'] == 21
    save(out / 'sdm_registration.json', registered)
    receipts = []; summaries = {}; count = (raw.notna() & labels.notna()).sum(axis=1)
    coverage = bool(count.ge(50).all())
    if coverage:
        for policy, values in [('raw', raw), ('matched_baseline', matched)]:
            summaries[policy] = {}
            for split, dates in [('all', raw.index), ('first_half', raw.index[:21]), ('second_half', raw.index[21:])]:
                folder = out / 'diagnostics' / policy / split; folder.mkdir(parents=True)
                values.loc[dates].to_csv(folder / 'factor.csv'); labels.loc[dates].to_csv(folder / 'returns.csv')
                result = __import__('json').loads(FactorAnalysisTool().execute(factor_csv=str(folder / 'factor.csv'),
                    return_csv=str(folder / 'returns.csv'), output_dir=str(folder / 'analysis'), n_groups=5))
                receipts.append(dict(policy=policy, split=split, result=result)); save(out / 'factor_receipts.json', receipts)
                assert result['status'] == 'ok', result
                summaries[policy][split] = read(folder / 'analysis/ic_summary.json')
    gate = coverage and all(s['ic_mean'] > .03 and s['ir'] > .5 and s['ic_positive_ratio'] > .55
                  and s['ic_count'] >= (24 if k == 'all' else 12) for k, s in summaries.get('raw', {}).items())
    admitted = bool(gate and not duplicate)
    if not admitted:
        result = __import__('json').loads(SdmStatusTool().execute(action='disable', artifact_id=registered['artifact']['id'],
                          reason='Frozen excerpt-uncertainty predictive/coverage/dedup gate rejected;no sign/window rescue'))
        save(out / 'sdm_disable.json', result); assert result['status'] == 'ok'
    for name, digest in frozen.items():
        assert sha(name) == digest, name
    save(HERE / 'screen_results.json', dict(completed_at=datetime.now(timezone.utc).isoformat(),
        status='native_lexical_uncertainty_screen_complete', summaries=summaries, coverage_gate=coverage,
        predictive_gate=bool(gate), duplicate=duplicate, conditional_account_admission=admitted,
        actual_factor_analysis_calls=len(receipts), minimum_stocks=int(count.min()), maximum_stocks=int(count.max()),
        finite_factor_cells=int(raw.notna().sum().sum()), native_accounts=0, native_benches=0,
        independent_OOS=False, goal_complete=False, orders=0, services_changed=False))
    print('NATIVE_UNCERTAINTY_SCREEN', summaries.get('raw'), 'admitted', admitted, flush=True)


if __name__ == '__main__':
    main()
