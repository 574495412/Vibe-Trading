"""Freeze unchanged account/diagnostic rules before any new economic outputs."""
from datetime import datetime, timezone
import json
from pathlib import Path

from src.factors.registry import Registry
from src.quantlib.frozen_finbert import file_sha

ROOT = Path(__file__).resolve().parent


def main():
    manifest = json.loads((ROOT / 'capture_manifest.json').read_text())
    parent = ROOT.parent / 'us_operating_costs_native_20261112_v1/runtime/inputs_recent/prepared.json'
    price = ROOT.parent / 'us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv'
    clocks = ROOT.parent / 'financial_factor_expansion_20261105_v1/formation/decisions.json'
    paths = [parent, price, clocks, Path(manifest['source']), ROOT / 'protocol.json',
             ROOT / 'text_cleaning_implementation_amendment.json', ROOT / 'runtime/model/COMPLETE.json']
    protocol = dict(
        version=ROOT.name, frozen_at=datetime.now(timezone.utc).isoformat(),
        before_new_predictive_diagnostics_and_native_accounts=True,
        classification_input_outputs_already_observed=True,
        same_blend_predeclared_in_input_protocol=True,
        parent_prepared=str(parent), price_label_path=str(price), decision_clocks=str(clocks),
        event_manifest=manifest['source'], event_manifest_sha256=manifest['source_sha256'],
        factor_ids=['core_earnings_text_tone'],
        policies={
            'baseline': 'exact original monthly Top10/drop1 adaptive budget',
            'text_blend': '75%baseline percentile+25%positive tone percentile; unknown fallback baseline percentile',
            'text_neutral': 'same finite mask;all known tone values zero;identical blend/fallback;attribution control only'},
        costs=['standard', 'stress'], expected_native_accounts=6,
        account_contract=dict(market='US', fixed_universe='2022US495', initial_cash=10000,
            start='2023-04-03', end='2026-09-30', leverage=1, whole_shares=True,
            settlement='native original', return_basis='net_price_return_excluding_all_cash_dividends',
            standard_fee_bps=30, standard_fee_minimum=1, standard_slippage_bps=10,
            stress='double original costs', rebalance='original42monthlydecisions', top_k=10,
            drop_limit=1, adaptive_budget='original unchanged schedule'),
        factor_analysis=dict(splits=['all', 'first_half', 'second_half'], groups=5,
            panels=['raw_tone', 'matched_coverage_baseline', 'baseline', 'text_blend', 'text_neutral'],
            predictive_gate=dict(ic_mean_gte=.03, ir_gte=.5, positive_ratio_gte=.55),
            labels='same original next-month mature labels, not a new holding rule'),
        target=dict(actual_calendar_cagr_gte=.5, maximum_drawdown_gte=-.25),
        native_chain=['Registry', 'factor_analysis', 'supportedSignalEngine', 'hypothesis', 'configuration',
                      'scaffold', 'registration', 'actual backtest subprocess', 'link', 'actual SQLite initial bench'],
        input_gate='Require capture_terminal and inference_terminal both complete for full original manifest;no partial-cohort accounts',
        original_event_selection='exact original selected8K2.02event per decision;no text-based reselection',
        raw_correlations=['baseline', 'existing8Kresponse', 'existingGDELTtone'],
        no_rescue='No sign/window/weight/eligibility/cost/return basis tuning after predictive or financial outputs;retain failures and UNKNOWN',
        independent_oos=False, production_eligible=False, goal_complete=False,
        limitations=['same window reused across many hypotheses,not independent holdout',
                     'classifier tone is not expected return',
                     'source/model metadata clocks do not certify historical firstseen',
                     'same-mask neutral retains text-availability information;limit attribution claims accordingly',
                     'unsupported actual held material events remain UNKNOWN;no action/dividend data expansion'],
        source_dependencies={str(p): file_sha(p) for p in paths})
    with (ROOT / 'validation_protocol.json').open('x') as output:
        json.dump(protocol, output, indent=2)
        output.write('\n')
    registry = Registry()
    factor = registry.get('core_earnings_text_tone')
    (ROOT / 'registry_metadata.json').write_text(json.dumps(dict(
        metadata=factor.meta, health=registry.health(), actual_factor_analysis_calls=0,
        actual_native_accounts=0), indent=2) + '\n')


if __name__ == '__main__':
    main()
