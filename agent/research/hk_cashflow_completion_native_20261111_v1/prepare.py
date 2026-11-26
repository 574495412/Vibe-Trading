"""Bind the already frozen HK valuation signal to the native cash account."""
from datetime import datetime,timezone
from pathlib import Path

import yaml

from common import HERE,read,save,sha

DATA=HERE.parent/"hk_cashflow_completion_inputs_20261111_v1"
PRICE=HERE.parent/"hk_expansion_rd_20261107_v2"


def main():
    out=HERE/"runtime/inputs_HK_v1"
    out.mkdir(parents=True)
    source=read(DATA/"factor_protocol.json")
    cohort=read(DATA/"protocol.json")
    screening=DATA/"runtime/factors_v1"
    checked=read(screening/"review.json")
    assert checked["eligible_decisions"]==checked["decisions"]==69
    prepared=read(PRICE/"prepared.json")
    old=read(PRICE/"protocol.json")
    calendars=read(source["sources"]["calendar"]["path"])["markets"]["HK"]["calendars"]
    monthly=calendars["monthly"]
    symbols=cohort["intake_symbols"]
    bridge_source=Path(prepared["bridges"]["expanded50"])
    bridge=yaml.safe_load(bridge_source.read_text())
    bridge["sources"]=[dict(symbol=s,type="csv",path=str(PRICE/"inputs_v3"/f"{s}.csv"),columns={})
                       for s in sorted(symbols)]
    bridge_file=out/"bridge.yaml"
    bridge_file.write_text(yaml.safe_dump(bridge))
    input_hashes={}
    for r in bridge["sources"]:
        input_hashes[r["path"]]=prepared["input_hashes"][r["path"]]
        assert sha(r["path"])==input_hashes[r["path"]]
    e=PRICE/"inputs_v3/events.json"
    assert sha(e)==prepared["input_hashes"][str(e)]
    cfg=dict(codes=sorted(symbols),start_date=monthly["decisions"][0],evaluation_start_date=old["evaluation_start"],
             end_date=old["end"],source="local",interval="1D",initial_cash=old["initial_cash_hkd"],leverage=1,
             position_adjustment="rebalance",rebalance_mask=monthly["executions"],hk_cash_account=True,
             hk_require_explicit_lots=True,hk_lot_sizes={s:prepared["lots"][s] for s in symbols},
             hk_all_in_fee_bps=old["costs"]["standard"]["fee_bps"],hk_minimum_fee=old["costs"]["standard"]["minimum_fee"],
             slippage_hk=old["costs"]["standard"]["slippage_bps"]/10000,
             equity_max_previous_volume_fraction=old["max_previous_volume_fraction"],hk_unknown_cash_claim_value="zero",
             hk_settlement_dates=prepared["settlement_dates"],hk_corporate_actions=[r for r in read(e) if r["symbol"] in symbols])
    config=out/"base_config.json"
    save(config,cfg)
    from backtest.engines.global_equity import GlobalEquityEngine
    GlobalEquityEngine(cfg,market="hk")
    policies={"baseline":source["baseline"],"ocfy_blend":source["blend"]}
    factors=["core_momentum_252_21","core_low_volatility_63","core_equity_operating_cash_yield"]
    protocol=dict(frozen_before_account_outcomes=True,frozen_at=datetime.now(timezone.utc).isoformat(),
        factor_protocol_sha256=sha(DATA/"factor_protocol.json"),
        amendment="Same frozen formulas, weights, universe, costs and account rules; three missing source records admitted before this separate run.",
        prior_protocol_sha256=sha(HERE.parent/"hk_cashflow_value_native_20261111_v1/protocol.json"),references=[cohort["source_blog"]],
        factor_ids=factors,cohorts={"HK":dict(replay_split=source["replay_split"],market="HK",start=old["evaluation_start"],end=old["end"],top_k=3,
        budget=.8,decisions=len(monthly["decisions"]),policies=list(policies))},
        policies=policies,native_account_horizons=["monthly"],costs=["standard","stress"],
        claim_scenarios=["gross","zero"],replacement_limit=1,policy_overrides={},
        economic=dict(require_higher_cagr=True,drawdown_no_worse=True,both_costs_and_claims=True),
        uncertainty=dict(primary_claim="zero",block_length=6,family_size=2,draws=100000,seed=20261115),
        limitations=["Previously observed ten-company pilot within fixed 2019 50-stock cohort.",
                     "Expanded owner lot, vendor dividend, settlement and unsupported action research scenarios.",
                     "Source capex has mixed coverage. This uses operating cash flow only."],
        independent_oos=False,production_eligible=False,no_rescue=True)
    save(HERE/"protocol.json",protocol)
    (out/"protocol.json").write_bytes((HERE/"protocol.json").read_bytes())
    (out/"factor_receipts.json").write_bytes((screening/"factor_receipts.json").read_bytes())
    files=[Path(__file__),HERE/"protocol.json",DATA/"factor_protocol.json",DATA/"admitted_statements.json",
           screening/"review.json",screening/"factor_receipts.json",PRICE/"prepared.json",PRICE/"protocol.json",e,bridge_source]
    scores={}
    for policy in policies:
        path=screening/f"{policy}.csv"
        files.append(path)
        scores[policy]=dict(path=str(path),sha256=sha(path))
    prior=read(HERE.parent/"equity_exposure_attribution_native_20261111_v1/results.json")["accounts"][0]["run_dir"]
    item=dict(bridge=str(bridge_file),bridge_sha256=sha(bridge_file),base_config=str(config),base_config_sha256=sha(config),
              scores=scores,calendars={"monthly":monthly},input_hashes=input_hashes,prior_run=prior)
    save(out/"prepared.json",dict(cohort="HK",protocol_sha256=sha(HERE/"protocol.json"),
         markets={"HK":item},source_and_input_hashes={str(f):sha(f) for f in files}))
    print("FROZEN_ACCOUNT",sha(HERE/"protocol.json"),flush=True)


if __name__=="__main__":
    main()
