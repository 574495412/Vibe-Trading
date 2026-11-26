"""Freeze the local prediction hypothesis before any new exposure calculation."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    assert not (HERE/'protocol.json').exists()
    paths={
      'raw_policy':'agent/research/usmpd_source_native_20261114_v1/runtime/usmpd_observations.parquet',
      'raw_policy_seal':'agent/research/usmpd_source_native_20261114_v1/evidence_manifest.json',
      'price':'agent/research/us_connors_vix_native_20261112_v1/runtime/inputs_full_history/price.csv',
      'blocked':'agent/research/us_connors_vix_native_20261112_v1/runtime/inputs_full_history/nonordinary.csv',
      'market':'agent/research/source_strategy_rd_20261106_v1/inputs/SPY.US.csv',
      'baseline':'agent/research/us_momrev_native_20261113_v1/runtime/inputs_recent/baseline.csv',
      'labels':'agent/research/qlib_xgboost_source_native_20261113_v1/runtime/features/labels.csv',
      'prepared':'agent/research/us_momrev_bridge_native_20261113_v2/runtime/inputs_recent/prepared.json',
      'peer_catalog':'agent/research/cash_productivity_source_native_20261114_v1/runtime/analysis/deduplication.json'}
    for p in paths.values():assert (ROOT/p).is_file(),p
    protocol=dict(study=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),stage='before new beta,interaction,predictive diagnostics or account results',
        workflow=['agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md'],
        source='SF Fed USMPD2026Oct30 raw futures-change measurement;not source authors trading returns',
        reference_project='velikov-mihail/AssayingAnomalies:source MPE/anomaly-evaluation protocol;not replicated MPE signal or WRDS data',
        hypothesis='Cross-sectional relative price response to the latest observed policy-path repricing may persist into next month;estimate relative response betas only from earlier meetings,rank these betas and multiply by latest raw repricing',
        event_kind='Monetary Events',instrument='ED4',units='percentage_points',
        response='Event-local-session log(close/priorclose) stock minus same SPY logreturn;daily-price proxy,not source intraday stock response',
        timing='Only original actual XNYS event day and preceding consecutive session;event response completion=max(actual close,modeled policy window-end+60min);unknown/nonordinary either endpoint invalid',
        regression='Separate per-stock OLS intercept and slope using last40 prior source meetings;latest meeting excluded;only joint-complete rows among that fixed set;min24,centered shock sumsq>1e-12;no older-meeting backfill',
        prior_meeting_cutoff='Both shock availability and priced-response completion strictly earlier than latest event timestamp',
        latest='Select latest source monetary event whose explicit modeled window-end+60min is available by actual monthend close;must be<=63calendar days old;missing latest never replaced by older observation',
        score='(cross-sectional percentile rank(beta) - .5) * latest raw ED4,positive direction frozen',
        registry_id='core_macro_state_interaction',new_registry_definitions=0,
        predictive_gate=dict(splits=['all42','first21','last21'],ic_mean_gt=.03,ir_gt=.5,positive_fraction_gt=.55,min_ic_rows_full=24,min_ic_rows_half=12,min_stocks_each_month=50),
        label='Existing full-window native21session forward price labels,not rebalance interval;same495axes',
        dedup_gate=dict(max_mean_absolute_shared_Pearson=.99,min_shared_stocks=30,min_shared_dates=20,scope='Frozen available raw-panel catalog,not allRegistry'),
        conditional_accounts='Only all predictive/dedup gates pass:baseline,75/25native rank-combination blend,same-mask neutral;standard/stress,actual hypothesis/config/scaffold/SignalEngine/backtest/link/SQLite bench readback',
        account='Original2023Apr3-2026Sep30/USD10000/fixed2022US495+8execution successors/unlevered wholecash/original settlement/no cash dividends/monthendTop10drop1/original adaptivebudget;commission.003min1slippage.001,stressall2x',
        target=dict(calendar_net_CAGR_min=.5,max_drawdown_max=.25),
        limitation=['Retrospective event-clock model explicitly opted in;actual historical dissemination and vintage continuity uncertified','Daily relative event return differs from intraday identification','ED4 is raw quarterly futures repricing,not GSS orthogonal path or purified exogenous shock','Local continuation hypothesis,not MPE or USMPD source portfolio replication','All equity history observed,not independent OOS'],
        no_rescue='Do not reverse direction,change40/24/63,choose another instrument,event type,return window,rank transform,holding,weights,pool or costs after outcomes',
        inputs={k:dict(path=str(ROOT/p),sha256=sha(ROOT/p))for k,p in paths.items()},
        owner_hashes={str(ROOT/p):sha(ROOT/p)for p in ['agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md','agent/backtest/loaders/usmpd.py','agent/src/factors/zoo/core/macro_state_interaction.py','agent/src/factors/registry.py']},
        new_stock_OHLC_requests=0,new_dividend_requests=0,new_corporate_action_requests=0,orders=0,services_changed=False,goal_complete=False)
    (HERE/'protocol.json').write_text(json.dumps(protocol,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print('HYPOTHESIS_FROZEN',sha(HERE/'protocol.json'))
if __name__=='__main__':main()
