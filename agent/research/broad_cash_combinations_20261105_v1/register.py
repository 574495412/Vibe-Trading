"""Register two cash-accounting hypotheses before formation or return loading."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import subprocess

HERE = Path(__file__).resolve().parent
INPUTS = HERE.parent / 'broad_factor_inputs_20261105_v1'
SOURCE = HERE.parent / 'broad_universe_source_audit_20261105_v1'


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1048576), b''):
            h.update(chunk)
    return h.hexdigest()


def save(path, value):
    with Path(path).open('x') as f:
        json.dump(value, f, indent=2, sort_keys=True, allow_nan=False)
        f.write('\n')


def run():
    prior = read(INPUTS / 'protocol.json')
    proof = read(INPUTS / 'verification.json')
    if proof['status'] != 'PASS_INDEPENDENT_INPUT_ARITHMETIC_AND_RANK_DIAGNOSTICS':
        raise ValueError('Prior accounting-input audit is incomplete')
    protected = read(HERE.parent / 'factor_combinations_20261105_v1/protected_before.json')
    for path, expected in protected['files'].items():
        if sha(path) != expected:
            raise ValueError('Existing paper contract changed: ' + path)
    save(HERE / 'protected_before.json', {'captured_at_utc': datetime.now(timezone.utc).isoformat(),
        'files': protected['files']})
    paths = [INPUTS / n for n in ['protocol.json', 'features.json', 'verification.json', 'diagnostics.json',
        'source_study.md', 'input_completion.json']]
    paths += [SOURCE / 'anchor_security_links_v2.json',
        HERE.parent / 'financial_factor_expansion_20261105_v1/formation/decisions.json',
        HERE.parent / 'broad_security_lifecycle_20261105_v1/lifecycle_events.json',
        HERE.parent / 'broad_price_units_20261105_v1/checkpoint.json',
        HERE.parent / 'broad_price_units_20261105_v1/critical_cases.json']
    candidates = {
        'cash_after_capex_investment': {'components': {'F': '0.5', 'I': '0.5'},
            'hypothesis': 'Cash left after reported cash PPandE investment combined with restrained asset expansion can distinguish productive cash generation from expansion-dependent accounting growth.',
            'new_substance': 'F subtracts cash PPandE spending; it is not Q=min(CFO,NI)/assets and is not FCF/market value.',
            'component_controls': ['F_only_common', 'I_only_common']},
        'share_comp_cash_improvement': {'components': {'S': '0.5', 'C': '0.5'},
            'hypothesis': 'Cash generation after deducting reported share-based compensation, combined with improving CFO, can distinguish persistent shareholder-oriented cash generation from the level alone.',
            'new_substance': 'S deducts reported share-based compensation, not actual buybacks or exact dilution cost. C is a change and may reflect temporary working capital movements.',
            'component_controls': ['S_only_common', 'C_only_common']},
    }
    protocol = {
        'schema': 'broad-cash-combinations-v1', 'registered_at_utc': datetime.now(timezone.utc).isoformat(),
        'stage': 'FROZEN_BEFORE_FORMATION_AND_NEW_ECONOMIC_RESULTS',
        'objective': 'Find a complementary costed broad-cohort combination superior to SPY and the relevant single-factor controls; preserve failures and unknowns.',
        'scope': 'Fixed2022-12-30 historical SP500 issuer cohort; no current-membership replacement or outcome-based delisting exclusion.',
        'historical_security_labels': 503, 'historical_issuers': 500,
        'issuer_members': prior['issuer_members'], 'issuer_sectors': prior['issuer_sectors'],
        'unlinked_labels_retained': prior['unlinked_labels_retained'],
        'candidates': candidates, 'hypothesis_count': len(candidates),
        'formulas': {k: prior['formulas'][k] for k in ['F', 'I', 'S', 'C', 'Q']},
        'direction': 'Higher values are preferred; signed negative values remain known.',
        'fundamental_clock': prior['time'],
        'window': {'anchor': '2022-12-30', 'first_execution': '2023-01-03', 'last_mark': '2026-09-30',
            'formation_dates': 'Same45 month-end after-close timestamps as the sealed input study; execute next XNYS open.',
            'chronological_holdout': ['2025-01-01', '2026-09-30'],
            'development_report': ['2023-01-03', '2024-12-31'],
            'calendar_blocks': [['2023-01-03', '2023-12-29'], ['2024-01-02', '2024-12-31'],
                                ['2025-01-02', '2025-12-31'], ['2026-01-02', '2026-09-30']]},
        'normalization': {'method': 'Within fixed2022 sector, average tied ascending rank divided by(n+1).',
            'minimum_reference_issuers_per_sector': 10,
            'common_mask': ['F', 'I', 'S', 'C', 'Q'],
            'same_reference_sample_for_all_common_controls': True,
            'portfolio_sector_weights_are_not_forced_neutral': True,
            'unknown': 'Missing/conflicting/stale/late inputs are None, not zero or a neutral rank. All500 issuers remain in status records.',
            'lifecycle': 'No new target after a documented old-common termination when both effective date and source availability precede formation. Successor financial identity not yet linked remains unknown; do not silently continue stale old-CIK facts.',
            'tradeability': 'Formation is an intent, not a tradability claim. Resolve historical venue, halts, old/new security chains and source gaps before economic execution; a missing execution price cannot become a fabricated fill.'},
        'portfolio': {'top_issuers': 50, 'issuer_slot': '0.02', 'max_target_gross': '1',
            'tie_break': 'Issuer CIK ascending, then historical symbol ascending.',
            'share_classes': 'An issuer is ranked once. Split its slot equally across its historical listed classes; do not pick the retrospectively better class.',
            'fewer_than_50': 'One0.02 slot per eligible issuer; unused slots stay cash. No renormalization to fill missing slots.',
            'missing_industry_reference': 'That issuer has no score; its historical record is retained. No fallback to a current sector or global rank.',
            'common_equal_weight': 'Allocate common target gross equally over common rank-eligible issuers, then equally over their classes.',
            'rebalance': 'Monthly; no bands, fitted thresholds, leverage, shorts or borrowed buying power.'},
        'controls': {'F_only_common': ['F'], 'I_only_common': ['I'], 'S_only_common': ['S'],
            'C_only_common': ['C'], 'Q_only_common': ['Q'],
            'Q_only_all_known': 'Same industry-relative top50, but its own Q-known mask. Report against the less restricted original quality mechanism.',
            'equal_weight_common': 'Common eligible issuer universe at common target gross.',
            'SPY_matched_target_gross': 'Same common target budget; actual realized gross must be separately reported, not asserted equal.',
            'SPY_full_monthly': 'Full target gross with cash dividends reused on the same monthly schedule.',
            'QQQ_full_monthly': 'Full target gross opportunity-cost control; not automatically an alpha factor.'},
        'capital': {'initial_usd': '100000', 'initial_cash_only': True, 'currency': 'USD'},
        'costs': {'normal': {'fee_bps': '30', 'slippage_bps': '10'},
                  'double': {'fee_bps': '60', 'slippage_bps': '20'}},
        'execution_contract': {'share_lot': '1', 'shorts': False, 'margin': False,
            'sale_settlement': 'Existing native US T+2 then T+1 model; no unsettled-sale reuse.',
            'dividend_tax_rate': '0.30',
            'ordinary_dividend_cash_clock': 'Existing declared model: first session on/after issuer pay date, close+5min. Never ex-date reinvestment; not authenticated broker availability.',
            'corporate_actions': 'Require an isolated source-bound adapter for splits, distributions, mergers and separate rights. Price factors never supply legal share ratios. Retain unresolved contingent/fractional claims and distinguish them from spendable cash.',
            'unsupported_action_or_unknown_value': 'Report incomplete/unknown economics; do not omit assets, fill missing prices or substitute a zero payoff.',
            'future_source_corrections': 'New dated source evidence may repair inputs before returns are viewed; preserve versions and quantify changed targets. It cannot change formulas, signs, weights, topK or window.',
            'issuer_name_or_cik_change': 'Document dated legal continuity and financial-history mapping; current ticker equality alone is insufficient.'},
        'evaluation': {'economic_screen_both_costs': 'Full-period cumulative return > SPY_full_monthly; maximum marked daily drawdown <= SPY_full_monthly; positive holdout excess and outperformance in at least3of4 calendar blocks.',
            'combination_increment_both_costs': 'Full-period return must exceed each own component control, Q_only_common and Q_only_all_known. Other single-factor and QQQ results remain visible.',
            'risk_and_capacity': 'Report realized average/peak gross, cash, missing states, turnover, fees, slippage, contribution concentration, whole-share rounding and data/claim uncertainty.',
            'uncertainty': 'Paired log-return block bootstrap,21-session blocks,2000 draws,seed20261105; Bonferroni intervals across2 registered SPY comparisons. Descriptive, not an added significance promotion gate.',
            'retrospective_status': 'Historical holdout report is not pristine independent OOS after prior research; do not label it as such.',
            'paper_next': 'Only qualified complete accounts and execution validation proceed to a separate paper observation plan and ledger. Existing seven observers remain untouched.'},
        'history_seen': 'Prior ARK10 and factorETF economic studies and broad input coverage/dependence have been inspected. No economic returns of these two broad portfolios have been computed.',
        'independent_oos_verified': False, 'fit_parameters': False,
        'stop_rule': 'Evaluate this fixed family once; retain all failures and unknowns. No post-result weight, direction, topK, sector, stock-pool or window rescue.',
        'source_method_limits': 'Adapted accounting signals, not exact academic portfolio replications. Current-capture SEC facts and provider histories still require the stated source and execution checks.',
        'sources': {str(p): sha(p) for p in paths}, 'registration_code_sha256': sha(__file__),
        'git_head': subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip(),
        'orders_enabled': False, 'production_eligible': False, 'existing_paper_state_changed': False,
    }
    save(HERE / 'protocol.json', protocol)
    print({'registered_candidates': list(candidates), 'historical_issuers': 500, 'top_issuers': 50,
        'new_economic_returns_computed': False, 'protocol_sha256': sha(HERE / 'protocol.json')})


if __name__ == '__main__':
    run()
