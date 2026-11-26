"""Unchanged strategy on the subsequent continuous calendar, existing data only."""
from common import HERE,ROOT,STUDIES,PRIOR,read,freeze,sha


def main():
    protocol=read(PRIOR/'protocol.json')
    protocol.update(version=HERE.name,purpose='Later-period native validation of unchanged fixed2020-cohort candidate; cash dividends excluded consistently',
        previous_period=['2021-01-04','2022-12-30'],current_period=['2023-01-03','2026-09-30'],
        market_window_rule='First session after previous test through last common existing feature cutoff; no choice from returns',
        factor_diagnostics_splits=['all','2023','2024','2025','2026'],
        history_policy_contract='Prior disclosed-predecessor policy unchanged; reset boundaries pre2022 no longer lie in later rolling windows',
        reference_contract='Same pinned full publisher release; original505 columns, unchanged ranking and fallback; existing conditional nominal inputs and frozen native response replay',
        account_return_basis='All cash dividends excluded from stock and SPY accounts; retain noncash shareholder rights and terminal principal',
        source_policy='Existing data first, no exhaustive dividend/action fetch; only actual held material failures trigger followup',
        independent_oos=False,earlier_and_later_period_outcomes_previously_seen_in_other_cohorts=True,
        production_eligible=False)
    protocol['markets']['US'].update(start='2023-01-03',end='2026-09-30',replay_split='2025-01-01')
    protocol['calendar']='45 actual month-end observations2022Dec30..2026Aug31; nextXNYSopen; final2026Sep30'
    protocol['native_account_horizons']=['monthly'];protocol['claim_scenarios']=['zero'];protocol['costs']=['standard','stress']
    source_plan=read(STUDIES/'us_pre2021_return_panel_20261111_v1/protocol.json')
    protocol['full_publisher_source']=source_plan['source'];protocol['full_publisher_sha256']=source_plan['source_sha256']
    protocol['source_hashes']={str(PRIOR/'protocol.json'):sha(PRIOR/'protocol.json'),str(PRIOR/'completion.json'):sha(PRIOR/'completion.json'),
        source_plan['source']:source_plan['source_sha256'],str(STUDIES/'broad_price_units_20261105_v1/nominal_price_candidates.parquet'):sha(STUDIES/'broad_price_units_20261105_v1/nominal_price_candidates.parquet')}
    freeze(HERE/'protocol.json',protocol)
    print('FROZEN2023Jan..2026Sep,45months;505 original members;unchanged3-factor/risk/cost contracts;8 native accounts')


if __name__=='__main__':main()
