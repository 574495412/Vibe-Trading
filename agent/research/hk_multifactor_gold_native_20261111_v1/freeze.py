"""Freeze stock/gold rules and the exit campaign before any new net results."""
from datetime import datetime,timezone
from pathlib import Path
from common import HERE,ROOT,STUDIES,read,save,sha


def main():
    assert not (HERE/'protocol.json').exists()
    owner=STUDIES/'equity_downside_semivariance_native_20261111_v1'
    paths={'prepared':owner/'runtime/inputs_HK_v3/prepared.json','prior_results':owner/'results.json',
        'stock_scores':owner/'runtime/inputs_HK_v3/baseline.csv','factor_diagnostics':owner/'runtime/inputs_HK_v3/factor_receipts.json',
        'gold_lot2020':HERE/'runtime/primary/2840_2020_lot_change.pdf',
        'gold_lot2020_receipt':HERE/'primary_read_receipt.json','gold_lot2025':STUDIES/'expanded_pool_native_20261106_v1/sources/gold_lot.pdf',
        'gold_lot2025_receipts':STUDIES/'expanded_pool_native_20261106_v1/sources/native_document_receipts.json',
        'gold_yahoo':STUDIES/'expanded_pool_native_20261106_v1/sources/2840.HK_yahoo.json',
        'source_method':ROOT/'agent/src/quantlib/multi_asset_strategies.py',
        'lot_owner':ROOT/'agent/backtest/engines/hk_lot_reductions.py','native_engine':ROOT/'agent/backtest/engines/global_equity.py'}
    for year in [2020,2021,2022]:paths['gold_'+str(year)]=HERE/'runtime/new_gold_sources'/f'2840_{year}.json'
    for year in [2023,2024,2025,2026]:paths['gold_'+str(year)]=STUDIES/'expanded_pool_native_20261106_v1/sources'/f'02840_tencent_{year}.json'
    text=(owner/'run_native.py').read_text()
    replacements={
        "source_paper='Realised semivariance reference, local daily risk ranks and original stock factors'":"source_paper='Existing Registry stock factors plus a separate gold allocation sleeve'",
        'Frozen comparison of original ranks and matched 63-session downside and total risk blends.':'Prespecified stock multifactor and gold allocations, with common partial capacity and a planned last-month exit campaign.',
        "    factor_ids += [protocol['factor']['id']]\n":"",
        '"TOP_K":policy_rules["top_k"],"BUDGET":policy_rules["budget"]':'"TOP_K":policy_rules["top_k"],"BUDGET":policy_rules["budget"],"POLICY":policy',
        "ast.parse(signal)":"(run/'code/portfolio_plan.json').write_bytes(Path(prepared['portfolio_plan']).read_bytes())\n                            ast.parse(signal)",
        "'agent/backtest/engines/corporate_action_inputs.py',":"'agent/backtest/engines/corporate_action_inputs.py', 'agent/backtest/engines/hk_lot_reductions.py',",
    }
    for old,new in replacements.items():assert old in text,old;text=text.replace(old,new)
    (HERE/'run_native.py').write_text(text)
    (HERE/'audit_cash.py').write_bytes((owner/'audit_cash.py').read_bytes())
    audit=(HERE/'audit_cash.py').read_text();needle='lot = cfg["hk_lot_sizes"][symbol] if prefix == "hk" else 1'
    replacement=needle+'\n                for change in cfg.get("hk_board_lot_reductions", []):\n                    if change["symbol"].lstrip("0")==symbol.lstrip("0") and change["effective_date"]<=day:lot=change["new_lot"]'
    assert audit.count(needle)==1;(HERE/'audit_cash.py').write_text(audit.replace(needle,replacement))
    for name in ['signal_engine.py','run_native.py','audit_cash.py','target_audit.py']:
        paths[name]=HERE/name
    policies={'stock':'Unchanged stock multifactor ranking, budget0.8, Top3, one actual-holdings replacement',
        'gold':'Physical gold ETF2840, budget0.8 at each scheduled ordinary decision',
        'gold_trend':'Gold budget0.8 only when its completed10-month trend is positive; otherwise cash',
        'mix':'Stock multifactor0.4 plus gold0.4, unfilled slots remain cash',
        'mix_trend':'Stock multifactor0.4 plus gold0.4 only when its completed10-month trend is positive',
        'benchmark':'2800.HK budget1, same planned exit campaign and native fee/capacity rules'}
    save(HERE/'protocol.json',dict(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),before_new_net_account_results=True,
        inputs={k:dict(path=str(v),sha256=sha(v)) for k,v in paths.items()},
        cohorts={'HK':dict(market='HK',start='2021-01-04',end='2026-09-30',replay_split='2024-01-01',top_k=3,budget=.8,policies=list(policies))},
        policies=policies,costs=['standard','stress'],claim_scenarios=['gross','zero'],native_account_horizons=['monthly'],replacement_limit=1,policy_overrides={},
        references=['https://mebfaber.com/timing-model/','https://www1.hkexnews.hk/listedco/listconews/sehk/2020/0331/2020033100907.pdf',
            'https://www.spdrgoldshares.com/media/GLD/file/SPDR_Notice_2025-Board_lot_and_Multi-Counter_enhancement_EN.pdf'],
        execution=dict(partial_capacity=True,previous_session_volume_fraction=.001,keep_unfilled_orders=False,
            exit_campaign='Every actual exchange session in the final calendar month is a zero-target scheduled attempt; no new entries in September2026. No guessed terminal block fill.',
            cash='One shared HKD100000 native book; native T+2, lots and fees. No arithmetic mixing of separate backtest returns',
            stock_selection='Existing stock ranking and actual-holdings dropout; gold and ETF never enter stock selection'),
        economic=dict(candidates=['mix','mix_trend'],primary_control='stock',require_higher_CAGR=True,require_drawdown_no_worse=True,both_costs_and_claims=True,
            show_component_gold_controls=True,show_independent_market_ETF=True,no_post_result_rescue=True),
        limitations=['All histories and prior stock/gold results previously observed; not independent OOS',
            'Fixed ten-stock intake, conditioned publisher quotes and existing stock corporate-action contracts',
            'Half stock budget may drop unaffordable board lots; actual exposure is audited, not assumed80%',
            'Current quote versions and original publication availability models are not broker fill certification',
            'The common final-month exit campaign differs from old terminal-only liquidation; compare matched new controls, not old headline CAGR',
            'Stock factors and gold trend are separate sleeves; not a new cross-sectional gold factor or full Faber reproduction'],
        independent_oos=False,production_eligible=False,new_market_requests=3,new_primary_document_requests=1,full_universe_dividend_backfill=False))
    save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),before_new_financial_returns=True))
    print('FROZEN6 policies x2 costs x2 claim scenarios=24 native attempts;common final-month exit;no new dividends')


if __name__=='__main__':main()
