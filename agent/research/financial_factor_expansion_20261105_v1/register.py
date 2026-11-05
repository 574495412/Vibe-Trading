"""Freeze a distinct financial-mechanism family before its economic replay."""
from datetime import datetime, timezone
from pathlib import Path
import json
from .coverage import HERE
from ..us_factor_promotion_20261104 import historical_execution as h
from ..cross_market_promotion_20261104.paper_store import immutable_json


def register():
    previous = h.read(HERE.parent / 'factor_combinations_20261105_v1/protocol.json')
    coverage = h.read(HERE / 'coverage.json')
    paths = [HERE / 'coverage.json', HERE / 'coverage.py', HERE / 'references/receipts.json',
        HERE.parent / 'factor_etf_combinations_20261105_v1/data.json',
        HERE.parent / 'factor_etf_combinations_20261105_v1/completion.json',
        HERE.parent / 'factor_combinations_20261105_v1/adapter_parity.json',
        HERE.parent / 'factor_combinations_20261105_v1/replay_adapter.py',
        HERE.parent / 'factor_combinations_20261105_v1/factors.py',
        HERE.parents[1] / 'src/factors/zoo/core/cfo_improvement_assets.py',
        HERE.parents[1] / 'src/factors/zoo/fundamental/asset_growth.py',
        HERE.parents[1] / 'src/factors/base.py']
    sources = previous['sources'] | coverage['sources'] | {str(p): h.sha(p) for p in paths}
    sources.update({str(p): h.sha(p) for p in (HERE / 'references').glob('*.txt')})
    for path, digest in sources.items():
        if h.sha(path) != digest:
            raise ValueError('Source changed: ' + path)
    protocol = {k: previous[k] for k in ('capital', 'costs', 'anchor', 'window', 'execution', 'scope')}
    protocol.update(schema='financial-combination-family.v1', registered_at_utc=datetime.now(timezone.utc).isoformat(),
        hypothesis_count=3, candidates={'quality_investment': ['Q', 'I'],
            'quality_cashflow_improvement': ['Q', 'C'], 'quality_investment_cashflow': ['Q', 'I', 'C']},
        controls=['quality_only', 'investment_only', 'cashflow_improvement_only', 'universe_equal_weight',
            'spy_matched_gross', 'spy_full_monthly', 'qqq_full_monthly'],
        factors={'Q': 'min(CFO,parent NI)/current assets; unchanged conservative quality implementation',
            'I': '-(current assets - prior assets)/prior assets; existing asset_growth implementation',
            'C': '(current CFO - prior CFO)/current assets; existing core_cfo_improvement_assets implementation'},
        source_method_limits='SEC same-current-accession annual comparatives, not the OpenSourceAP Compustat monthly lag replication. No GPL code copied or executed. C is an existing restored factor, not a new invention.',
        normalization='Equal average-tie percentile ranks of library outputs within common eligible finite Q/I/C rows. Retain negative values. Unknowns never filled; no missing-component reweighting.',
        portfolio={k:v for k,v in previous['portfolio'].items() if k!='quality_momentum_sleeves'},
        benchmark_rules='SPY matched gross and SPY/QQQ full gross monthly targets; issuer distributions at 70% net; cash credited after issuer pay-date close (first following session if needed), modeled broker timing, not authenticated payment. No interest. Separate idealized gross ex-date total-return reference.',
        evaluation={'balanced': 'Both costs: net return above full monthly SPY, matched gross SPY and each single factor; max close DD <= full SPY; 2025-2026Sep continuous excess vs full SPY positive; >=3 of 4 calendar blocks above full SPY; annualized log-excess bootstrap lower bound >0.',
            'gross_index_reference': 'Must separately show return difference vs idealized gross-dividend SPY total return before claiming broad index outperformance.',
            'qqq': 'Report stronger growth-index alternative at same costs; not silently choose only the easier benchmark.',
            'uncertainty': 'Paired log-return circular bootstrap,21-session blocks,2000 draws,seed20261105,one-sided Bonferroni across3. Descriptive, previously viewed history, not independent OOS.',
            'concentration': 'All returns, drawdowns, annual blocks, positive-profit concentration, turnover, realized gross, missingness, EXAS claim haircut retained; no post-result selection or retuning.'},
        history_already_viewed=True, independent_oos_verified=False, fitted_parameters=0,
        motivation='Different financial mechanisms: profitability level, investment growth and cash-flow change. Prior price-factor family remains rejected; do not retune it.',
        goal='Seek stronger net complete-account factor combinations, not guarantee a profitable discovery.',
        sources=sources, orders_enabled=False, production_eligible=False, existing_paper_state_changed=False)
    immutable_json(HERE / 'protocol.json', protocol)
    print(json.dumps({'protocol_sha256': h.sha(HERE / 'protocol.json'), 'accounts': 20, 'candidates': list(protocol['candidates'])}))


if __name__ == '__main__':
    register()
