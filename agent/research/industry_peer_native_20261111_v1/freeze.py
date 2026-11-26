"""Prespecify source repair, two combinations and comparable native accounts."""
from datetime import datetime, timezone
from common import HERE,ROOT,read,save,sha


def main():
    assert not (HERE/'protocol.json').exists()
    base=HERE.parent/'broad_universe_source_audit_20261105_v1'
    anchor_path=base/'anchor_security_links_v2.json';anchor=read(anchor_path)
    cik_members={}
    for symbol,row in anchor['members'].items():
        if row['issuer_cik']:cik_members.setdefault(row['issuer_cik'],[]).append(symbol)
    assert len(cik_members)==498
    headers=[];hashes={str(anchor_path):sha(anchor_path)}
    for cik,members in sorted(cik_members.items()):
        path=base/'financial_coverage'/(cik+'.json');data=read(path);hashes[str(path)]=sha(path)
        candidates=[r for r in data['annual_records'].values() if r['available_at']<='2022-12-30T21:00:00+00:00' and r['form'] in ['10-K','10-K/A']]
        latest=max(candidates,key=lambda r:r['available_at']) if candidates else None
        headers.append(dict(cik=cik,members=members,accession=latest['accession'] if latest else None,
                            available_at=latest['available_at'] if latest else None,
                            form=latest['form'] if latest else None,missing_before_anchor=latest is None))
    source=HERE.parent/'reported_shares_inputs_20261105_v1/features.json';hashes[str(source)]=sha(source)
    protocol=dict(frozen_at=datetime.now(timezone.utc).isoformat(),prior_results_seen=True,
        new_industry_factor_or_account_results_seen=False,local_version='0.1.18',
        source_commit='9f053398c4995651d822e90d81526d0644c6f3e5',
        references=[
            'https://raw.githubusercontent.com/OpenSourceAP/CrossSection/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/IndMom.py',
            'https://www.aqr.com/insights/research/journal-article/do-industries-explain-momentum',
            'https://www.sec.gov/edgar/searchedgar/sampleheader.htm'],
        identity_and_classification=dict(source='Original SEC filing header for exact matched filer CIK',
            cutoff='2022-12-30T21:00:00+00:00',fixed_anchor_not_dynamic_history=True,
            no_current_sic_backfill=True,header_plan=headers,
            public_transport='Native shared SEC throttle, configured existing contact UA, >=1s, one ordinary index-headers.html request per accession; stop on denial; no retries/route or identity rotation'),
        factor=dict(id='core_sec_industry_momentum_5m',monthly_return_lags=[1,2,3,4,5],
            formula='Industry sum(current positive market-value proxy * compound five lagged monthly total returns) / sum(valid current proxy weights); include own stock per source',
            peer_group='First two digits of source-verified four-digit SIC, fixed anchor; not GICS sector or exact contemporaneous CRSP SIC',
            market_value='Existing source-bound reported-share nominal market-equity proxy at same month-end; not exact CRSP cap; keep stale/multiclass/missing proxy unknown',
            min_valid_peers=5,min_peer_coverage=.8,
            denominator='All classified securities in fixed495 cohort for each industry; valid momenta/weights count toward coverage',
            missing='No zero fill; all five consecutive lagged month returns required; censor nonordinary action months; no current returns in momentum',
            source_difference='Pinned source comment says6months but actually compounds5 prior months. Local stricter complete-return, minpeer/coverage rules; SEC anchor SIC and cap proxy are explicit adaptations, not exact paper/CRSP reproduction'),
        factor_ids=['core_momentum_252_21','core_momentum_acceleration_231_21','core_filing_response_excess_return','core_sec_industry_momentum_5m'],
        policies={'momentum':'Common-pool M percentile', 'industry':'Industry momentum percentile',
                  'momentum_industry':'Equal percentiles M and industry',
                  'combined':'Original M/A/F score recomputed on common M/A/industry qualification',
                  'combined_industry':'Equal original composite score and industry percentile',
                  'benchmark':'SPY native cash control'},
        markets={'US':dict(start='2023-04-03',end='2026-09-30',replay_split='2025-01-01',top_k=10,budget=1.,
                          policies=['momentum','industry','momentum_industry','combined','combined_industry','benchmark'])},
        policy_overrides={'benchmark':dict(top_k=1,budget=1.)},native_account_horizons=['monthly'],
        costs=['standard','stress'],claim_scenarios=['gross','zero'],replacement_limit=1,
        account='USD10000, whole shares, actual-holdings dropout1, month-end prior close decision/next XNYS open, native US settlement/corporate actions/terminal close;30bp commission,min$1,10bp slip;all2xstress',
        prediction=dict(labels='Adjacent-month nonoverlapping total-return labels; unsupported nonordinary action months unknown',
                        thresholds=dict(ic_mean=.03,ir=.5,positive_ratio=.55,min_count=12),
                        require_new_component_and_combinations_all_train_replay=True),
        economic_gate=dict(candidate_pairs={'momentum_industry':'momentum','combined_industry':'combined'},
                           cagr_above_own_and_SPY=True,both_costs_and_claims=True,max_drawdown=.30,
                           drawdown_no_worse_than_own_control=True,replay_return_above_own=True),
        uncertainty=dict(owner='backtest.validation.paired_block_bootstrap',block_months_main=6,
                         sensitivity_blocks=[3,12],repetitions=100000,seed=20261111,local_comparisons=8,
                         complete_historical_search_trials_unknown=True),
        input_hashes=hashes,fixed_estimators=1,fixed_combinations=2,
        no_rescue=['sign flips','weight/window tuning','dropping stocks based on outcomes'],
        limitations=['Fixed2022 stock cohort/classification and present data vintage; not independent OOS',
                     'Source SIC and marketcap proxies differ from source CRSP fields; preserve unknown and raw header bytes',
                     'Native input/registry/SignalEngine/backtest/actualbench chain required; no outside account engine',
                     'No orders/deployment/services or paper/live promotion'],
        independent_oos=False,production_eligible=False,broader_goal_complete=False)
    save(HERE/'protocol.json',protocol);save(HERE/'freeze_receipt.json',dict(protocol_sha256=sha(HERE/'protocol.json'),frozen_before_new_industry_values_and_accounts=True))
    print('FROZEN',len(headers),'issuer headers;two combinations;24 native account cases',flush=True)


if __name__=='__main__':main()
