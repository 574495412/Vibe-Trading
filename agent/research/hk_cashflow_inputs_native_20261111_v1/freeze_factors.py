"""Seal the HK valuation factor test before generating ranks or return labels."""
from datetime import datetime,timezone

from common import HERE,ROOT,read,save,sha
from freeze import EXPANDED


def main():
    assert not (HERE/"factor_protocol.json").exists()
    data=read(HERE/"admitted_statements.json")
    assert len(data["rows"])==70 and data["counts"]["admitted"]>=60
    sources={
        "admitted_annual":HERE/"admitted_statements.json",
        "intake_protocol":HERE/"protocol.json",
        "price_prepared":EXPANDED/"prepared.json",
        "hk_fx_prepared":HERE.parent/"equity_exposure_attribution_native_20261111_v1/runtime/inputs_HK_v1/prepared.json",
        "pilot":HERE.parent/"us_cashflow_yield_native_20261111_v1/hk_cashflow_source_pilot.json",
        "calendar":HERE.parent/"equity_correlation_cap_native_20261111_v1/runtime/inputs_HK_v1/prepared.json",
    }
    save(HERE/"factor_protocol.json",dict(frozen_at=datetime.now(timezone.utc).isoformat(),
         sources={k:dict(path=str(p),sha256=sha(p)) for k,p in sources.items()},
         sample=["2020-12-31","2026-08-31"],replay_split="2024-01-01",
         label_horizons=["next_month_end","63_sessions_nonoverlap"],
         primary="next_month_end", min_names=5, fiscal_age_limit_days=550, max_fx_age_days=14,
         factors=dict(operating_cash_yield="core_equity_operating_cash_yield",momentum="core_momentum_252_21",
                      low_volatility="core_low_volatility_63"),
         baseline="50% 252–21 session total-return momentum rank plus 50% 63-session low volatility rank.",
         blend="75% baseline plus 25% annual operating cash flow to reported market equity rank.",
         predictive=dict(ic_mean=.03,ir=.5,positive_ratio=.55,min_observations=8,require_all_and_replay=True),
         limitations=["Ten-company 2019 anchor intake within an original 50-name cohort.",
                      "FX and as-traded nominal share basis enforced; unsupported events censor data.",
                      "Nonoverlapping total-return proxy labels, distinct from funded accounts."],
         freeze_before_results=True, independent_oos=False,no_rescue=True))
    print("FROZEN_HK_FACTOR",sha(HERE/"factor_protocol.json"),flush=True)


if __name__=="__main__":
    main()
