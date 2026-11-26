"""Freeze source and research contracts before new financial values/results."""
from datetime import datetime, timezone
from common import HERE, ROOT, read, save, sha


def main():
    assert not (HERE / 'protocol.json').exists()
    source = ROOT / 'agent/research/hkex_filing_data_20261111_v1/collection_summary.json'
    collection = read(source)
    documents = []
    hashes = {str(source): sha(source)}
    for window in collection['windows']:
        if window['year'] < 2020:
            continue
        records = window['records_path']
        assert sha(records) == window['records_sha256']
        hashes[records] = sha(records)
        for record in read(records):
            if 'Final Results' in record['classification']:
                documents.append(dict(symbol=window['symbol'], collection_year=window['year'], **record))
    assert len(documents) == 81 and len({r['symbol'] for r in documents}) == 10
    owners = ['agent/src/skills/factor-research/SKILL.md',
              'agent/src/skills/multi-factor/SKILL.md',
              'agent/src/skills/strategy-dev-manager/SKILL.md',
              'agent/src/factors/zoo/fundamental/roa.py',
              'agent/src/factors/zoo/fundamental/asset_growth.py',
              'agent/backtest/loaders/annual_filing_inputs.py',
              'agent/backtest/engines/global_equity.py']
    protocol = dict(
        frozen_at=datetime.now(timezone.utc).isoformat(), prior_historical_results_seen=True,
        new_financial_values_and_results_seen=False, local_version='0.1.18',
        head='915f2713e2d5476a26663c69f32c5a9a1d4bea64',
        owner_hashes={p: sha(ROOT / p) for p in owners},
        scope='HK annual fundamental input extension and two fixed native multifactor combinations',
        factors=['core_momentum_252_21', 'fund_roa', 'fund_asset_growth'],
        financial_definition=dict(
            roa='Annual consolidated profit after tax including noncontrolling interests / same-report closing consolidated total assets; native ending-assets convention, not average-assets ROA',
            asset_growth='(same-report current consolidated total assets / prior adjacent annual consolidated total assets)-1; native factor reverses direction',
            required_fields=['consolidated_profit_after_tax', 'total_assets', 'previous_total_assets'],
            allowed_currencies=['HKD', 'CNY', 'USD'],
            unit='Explicit ISO currency and scale for each field; exact Decimal normalization; ratios need same currency, no FX inference',
            current_period='Annual 330-400days; actual period start/end and comparative date verified from tables',
            selected_statement='Latest available annual financial statement for issuer; later restatement/correction or nonfinancial notice is classified explicitly; do not overwrite earlier history with future comparatives',
            invalid_latest_statement='UNKNOWN fields invalidate that snapshot; do not silently retain previous known fields',
            no_imputation=True, no_sector_neutralization=True,
            sector_limitation='Ten stock cross-section mixes banks, insurance and nonfinancials; ROA may mostly encode sector; not an independent sector-neutral profitability claim',
            extraction='Numeric row, column year, table scope, units, PDF page and source SHA required; no headline adjusted/operating/non-GAAP profit substituted',
            no_unread_pdf_certification=True),
        clock=dict(availability='HKEX exact release_utc +1h', latest_known_only=True,
                   decision='Actual month-end session close+15min, next actual XHKG session open',
                   max_period_end_age_days=550, historical_vintage_certified=False,
                   current_metadata_cancellation_revision_clock_unknown=True),
        account=dict(market='HK', start='2021-01-04', end='2026-09-30', replay_split='2024-01-01',
                     initial_cash=100000, currency='HKD', fixed_symbols=sorted({r['symbol'] for r in documents}),
                     policies=['momentum', 'momentum_roa', 'momentum_roa_investment', 'benchmark'],
                     combination='Equal percentile ranks via native quantlib; all stock policies rank on common M/Q/I eligibility; no missing component fallback',
                     top_k=3, budget=.8, benchmark='2800.HK', benchmark_budget=1.,
                     elective_replacement_limit=1, whole_lots=True, settlement='native T+2',
                     capacity='prior daily volume 0.1%',
                     costs=dict(standard=dict(all_in_fee=.005, minimum_fee=15., slippage=.001), stress_multiplier=2),
                     claim_scenarios=['gross', 'zero'], engine='native HK cash account and timed dividends; same frozen raw inputs; terminal close'),
        prediction=dict(labels='Nonoverlapping adjacent month-end native dividend holding labels, missing/nonordinary unsupported action windows censored',
                        threshold=dict(ic_mean=.03, ir=.5, positive_ratio=.55, min_observations=12),
                        require_new_component_and_combination_pass_all_train_replay=True),
        economic_gate=dict(candidates=['momentum_roa', 'momentum_roa_investment'],
                           controls=['momentum', 'benchmark'],
                           both_costs_both_claims=True, higher_cagr_than_controls=True,
                           max_drawdown=.30, drawdown_no_worse_than_momentum=True,
                           replay_return_above_controls=True),
        uncertainty=dict(owner='backtest.validation.paired_block_bootstrap', block_months_main=6,
                         sensitivity_blocks=[3, 12], repetitions=100000, seed=20261111,
                         local_comparisons=8, full_search_multiplicity_unknown=True),
        source_metadata_hashes=hashes, source_documents=documents,
        fixed_estimators=2, fixed_combinations=2, independent_oos=False,
        production_eligible=False, no_orders_or_service_changes=True,
        broader_goal_complete=False,
        publication_references=[
            'https://www.fidelity.com/learning-center/trading-investing/fundamental-analysis/management-growth-ratios',
            'https://www.cfainstitute.org/sites/default/files/-/media/documents/support/programs/cfa/cfa_program_level_ii_financial_ratio_list.pdf'],
        github_definition_reference='Existing native factor implementations and prior pinned OpenSourceAP asset-growth audit; not exact academic universe or paper portfolio reproduction',
        rescue_prohibited=['signal sign flip', 'weight optimization', 'threshold/window optimization', 'drop stocks based on returns'])
    save(HERE / 'protocol.json', protocol)
    save(HERE / 'freeze_receipt.json', dict(protocol_sha256=sha(HERE / 'protocol.json'), frozen_before_new_values_and_results=True))
    print('FROZEN', len(documents), 'classified documents, ten issuers, two fixed combinations', flush=True)


if __name__ == '__main__':
    main()
