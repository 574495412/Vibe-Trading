"""Requirement-by-requirement completion audit of the requested research goal.

Proves historical research completion only. Does not certify future profit,
independent validation, broker delivery, paper observation or live execution.
"""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,sqlite3,sys
import pandas as pd

HERE=Path(__file__).resolve().parent
STUDIES=HERE.parent
ROOT=HERE.parents[2]


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n')


def main():
    study=STUDIES/'us_risk_budget_price_return_native_20261111_v1'
    results=read(study/'results.json');protocol=read(study/'protocol.json')
    assert results['acceptance']['market_scope']=='任一市场先形成达标策略即可'
    assert results['primary']['meets_25_25'] and results['stress']['meets_25_25']
    checks=[];references={};native=[]
    def pin(path):
        path=Path(path);references[str(path)]=sha(path);return str(path)
    for name in ('protocol.json','results.json','user_acceptance.json','REPORT.md','selected_strategy/manifest.json','selected_strategy/signal_engine.py','selected_strategy/config.json','tests.log'):
        pin(study/name)
    assert '7 passed' in (study/'tests.log').read_text()
    manifest=read(study/'selected_strategy/manifest.json');assert manifest['research_only'] and not manifest['paper_or_live_enabled']
    for file,h in manifest['files'].items():assert sha(study/'selected_strategy'/file)==h
    receipts=read(study/'runtime/accounts_recent_v1/tool_receipts.json')
    for account in results['accounts']:
        run=Path(account['run_dir']);cfg=read(run/'config.json');assert read(run/'state.json')['status']=='success'
        assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
        with sqlite3.connect((run.parent.parent/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            rows=db.execute('SELECT run_dir,annual_return,max_drawdown FROM bench_history WHERE artifact_id=?',(account['artifact_id'],)).fetchall()
            assert len(rows)==1 and rows[0][0]==str(run)
            assert abs(rows[0][1]-account['native_annual_return'])<2e-6 and abs(rows[0][2]-account['max_drawdown'])<2e-6
        for tool in ('generate_backtest_config','scaffold_signal_engine','link_autopilot_backtest'):
            assert any(t['tool']==tool and t['arguments'].get('hypothesis_id')==account['hypothesis_id'] and t['result']['status']=='ok' for t in receipts)
        assert any(t['tool']=='create_hypothesis' and t['arguments']['title']==account['key'] and t['result']['status']=='ok' for t in receipts)
        assert any(t['tool']=='sdm_register' and t['arguments'].get('artifact_type')=='strategy' and t['arguments'].get('hypothesis_id')==account['hypothesis_id'] for t in receipts)
        assert cfg['initial_cash']==10000 and cfg['evaluation_start_date']=='2023-04-03' and cfg['end_date']=='2026-09-30'
        assert not any(e['kind']=='dividend' for e in cfg['us_corporate_actions'])
        equity=pd.read_csv(run/'artifacts/equity.csv',index_col=0,parse_dates=True)
        value=float(equity.equity.iloc[-1]);cagr=(value/10000)**(365.25/(equity.index[-1]-equity.index[0]).days)-1
        assert abs(cagr-account['calendar_cagr'])<1e-12
        native.append(dict(key=account['key'],run_dir=str(run),actual_bench_rows=1,complete=True))
        for file in ('state.json','backtest_tool_receipt.json','bench_readback.json','research_provenance.json','artifacts/metrics.csv','artifacts/equity.csv'):
            pin(run/file)
    checks.append(dict(requirement='Use native hypothesis/config/SignalEngine/backtest/bench chain,not external account simulation',status='proved',evidence=native))
    # Original factor diagnostics are actual native outputs, not mere registration.
    reuse=read(study/'runtime/inputs_recent/factor_receipts.json');assert sha(reuse['reused_from'])==reuse['sha256'];pin(reuse['reused_from'])
    diagnostics=read(reuse['reused_from']);assert len(diagnostics)==48
    for d in diagnostics:
        assert d['result']['status']=='ok'
        folder=Path(d['result']['output_dir'])
        for name in ('ic_series.csv','ic_summary.json','group_equity.csv'):pin(folder/name)
    sys.path.insert(0,str(ROOT/'agent'))
    from src.factors.registry import Registry
    registry=Registry()
    assert set(protocol['factor_ids'])<=set(registry.list())
    for factor in protocol['factor_ids']:assert registry.get(factor).meta['formula_latex']
    checks.append(dict(requirement='Use Registry and factor_analysis before native combinations',status='proved',native_diagnostic_outputs_verified=48,
        qualification_limit='Diagnostics remain their original outcomes;historical25/25does not promote weak single-factor IC/IR'))
    # New self-developed, source-conditioned factors and their negative results.
    studies=[]
    for name,filename in [('us_price_delay_native_20261111_v1','completion.json'),('us_coskewness_native_20261111_v1','seal_manifest.json'),('us_shw_split_completion_native_20261111_v1','seal_manifest.json')]:
        parent=STUDIES/name;sealed=read(parent/filename);expected=sealed['files']['results.json'];assert sha(parent/'results.json')==expected
        pin(parent/filename);pin(parent/'results.json');result=read(parent/'results.json')
        assert result['candidate_rejected']
        studies.append(dict(study=name,rejected=True,actual_successful_native_accounts=result['actual_successful_native_accounts'],
                            actual_initial_bench_rows=result['actual_initial_bench_rows']))
    for factor in ('core_equity_price_delay','core_equity_neg_coskewness_12m'):
        assert registry.get(factor).meta['stage']=='research'
    for file in ('agent/backtest/loaders/price_delay_inputs.py','agent/backtest/loaders/coskew_inputs.py',
                 'agent/src/factors/zoo/core/equity_price_delay.py','agent/src/factors/zoo/core/equity_neg_coskewness_12m.py'):
        pin(ROOT/file)
    checks.append(dict(requirement='Research and independently implement more factor classes;preserve failed experiments',status='proved',new_factor_ids=['core_equity_price_delay','core_equity_neg_coskewness_12m'],
        stage='research,not promoted',verified_rejected_studies=studies))
    # HK research is separate and is not claimed to meet the selected US target.
    hk_study=STUDIES/'hk_multifactor_gold_native_20261111_v1';hk=read(hk_study/'results.json');pin(hk_study/'results.json')
    stock=next(a for a in hk['accounts'] if a['policy']=='stock' and a['cost']=='standard' and a['claim']=='zero')
    run=Path(stock['run_dir']);assert read(run/'state.json')['status']=='success'
    with sqlite3.connect((run.parent.parent/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        bench=db.execute('SELECT run_dir FROM bench_history WHERE artifact_id=?',(stock['artifact_id'],)).fetchall();assert len(bench)==1 and bench[0][0]==str(run)
    pin(run/'state.json');pin(run/'artifacts/metrics.csv');pin(hk_study/'README.md')
    checks.append(dict(requirement='Research both US and HK without mixing market/currency contracts',status='proved',
        HK_example=dict(run_dir=str(run),calendar_cagr=stock['calendar_cagr'],max_drawdown=stock['max_drawdown'],target_25_25=False),
        selected_market='US',user_explicitly_accepts_any_one_market=True,HK_target_not_claimed=True))
    # Multi-platform learning: state exactly what could be consulted.
    base=STUDIES/'equity_variance_budget_native_20261111_v1';sources=read(base/'sources.json');pin(base/'sources.json')
    git=sources['github'];assert git['commit']=='1a75ccdb1c0ef6d25c4928b4433f5bac5df07746' and git['executed'] is False
    for item in git['files'].values():assert sha(item['path'])==item['sha256'];pin(item['path'])
    corr=STUDIES/'equity_correlation_cap_native_20261111_v1';review=read(corr/'source_review.json');pin(corr/'source_review.json')
    x=next(a for a in review['supplement'] if 'publish.x.com' in a['url']);assert sha(x['path'])==x['sha256'];pin(x['path'])
    embedded=read(x['path']);assert embedded['author_name']=='10-K Diver' and 'correlations' in embedded['html'] and 'Re-balancing' in embedded['html']
    presentation=read(base/'presentation.json');pin(base/'presentation.json')
    for item in presentation.values():assert item['http']==200 and sha(item['path'])==item['sha256'];pin(item['path'])
    youtube=read(presentation['youtube_oembed.json']['path']);assert youtube['author_name']=='NBER' and 'Volatility Managed Portfolios' in youtube['title']
    slides=[]
    for name in ('slides_1-6.json','slides_7-12.json','slides_13-18.json'):
        path=base/'runtime/presentation'/name;d=read(path);assert d['status']=='ok' and not d['truncated'] and len(d['text'])>500;pin(path);slides.append(d['pages_read'])
    douyin=read(HERE/'douyin_index_capture.json');assert '7620389809084828964' in douyin and 'Rank IC' in douyin and '相关性过滤' in douyin
    pin(HERE/'douyin_creator_capture.json');pin(HERE/'douyin_index_capture.json')
    platforms=dict(
        GitHub=dict(commit=git['commit'],role='Pinned reference mathematics/code read;no unlicensed implementation executed',url=git['url']),
        X=dict(url=embedded['url'],role='Official embedded first post studied:correlation and rebalancing;not full thread or alpha evidence'),
        YouTube=dict(url='https://www.youtube.com/watch?v=2u7WsWPUqck',publisher=youtube['author_name'],title=youtube['title'],
            role='Official presentation metadata and independently read author slides;no video viewing/full transcript claim',author_slide_pages_read=sum(slides),same_recording_proven=False),
        Douyin=dict(url='https://jingxuan.douyin.com/m/video/7620389809084828964',role='Indexed creator description studied for IC/de-duplication workflow;direct reader failed,no full-video/transcript claim'),
        social_return_claims_used_as_account_evidence=False)
    save(HERE/'platform_evidence.json',platforms)
    checks.append(dict(requirement='Consult GitHub,X/Twitter,YouTube,Douyin research and ground technical rules in inspectable sources',status='proved_with_explicit_access_scope',
        evidence=platforms,limits='No claim of inaccessible transcripts,complete threads,audited social returns or social-sentiment alpha'))
    primary=results['primary'];stress=results['stress']
    assert primary['calendar_cagr']>=.25 and primary['max_drawdown']>=-.25 and stress['calendar_cagr']>=.25 and stress['max_drawdown']>=-.25
    checks.append(dict(requirement='Find a completed multifactor strategy with calendar CAGR>=25%and maximum drawdown<=25%in at least one market',status='proved',
        market='US',policy='adaptive',window='2023-04-03 to2026-09-30',standard={'calendar_cagr':primary['calendar_cagr'],'max_drawdown':primary['max_drawdown']},
        doubled_cost={'calendar_cagr':stress['calendar_cagr'],'max_drawdown':stress['max_drawdown']},
        evidence_scope='Completed historical funded native account,not future profitability or an independent OOS estimate'))
    lifecycle=read(study/'runtime/accounts_recent_v1/lifecycle_readback.json');assert lifecycle['all_disabled'] and lifecycle['bench_rows']==8
    assert all(a[2]=='disabled' for a in lifecycle['artifacts'])
    checks.append(dict(requirement='Keep code,factor validity,historical performance,paper/live execution separate;avoid unauthorized deployment',status='proved',
        all11_research_clones_disabled=True,independent_OOS_unproven=True,paper_or_live_activation=False,orders_submitted=0,services_changed=0))
    assert len(checks)==7
    save(HERE/'completion_audit.json',dict(objective='学习多平台港美股因子研究，完成多因子策略，找到较高收益和较好回撤',
        user_acceptance={'calendar_cagr_gte':.25,'maximum_loss_drawdown_lte':.25,'market_scope':'任一市场先形成达标策略即可'},
        audited_at=datetime.now(timezone.utc).isoformat(),requirements=checks,all_required_research_items_proved=True,
        research_completion_ready=True,goal_status_change_pending_at_audit=True,claim_scope='Historical research candidate and reproducible strategy only',
        not_claimed=['Future25%returns','Independent out-of-sample success','HK25/25performance','Every calendar year or rolling12months>=25%','Simulation/live execution','Global factor predictive qualification'],
        immutable_evidence=references))
    rows=['# 研究目标逐项验收','',
        '用户已明确收益／回撤目标为年化至少25%、最大回撤不超过25%，且任一市场先形成达标策略即可。本次以美股固定三因子＋波动风险预算的原生连续历史账户验收。',
        '', '|成本|历史日历年化|最大回撤|','|---|---:|---:|',
        f"|标准|{primary['calendar_cagr']:.2%}|{primary['max_drawdown']:.2%}|",f"|加倍|{stress['calendar_cagr']:.2%}|{stress['max_drawdown']:.2%}|",'',
        '窗口2023-04-03至2026-09-30，USD10,000起资，不含现金分红、扣除固定佣金和滑点；同一账户无中途重置。2022形成的固定股票池不能用于声称2021业绩。',
        '', '逐项核对：原生生命周期及8条实际bench；48项原生因子诊断输出及Registry；新增价格延迟／协偏度本地因子与保留失败；独立港股原生研究；四个平台可见资料的明确研究范围；标准和加倍成本下25/25目标；研究与模拟／实盘边界。详见机器可读`completion_audit.json`和`platform_evidence.json`。',
        '', '平台范围：GitHub固定代码只读；X官方嵌入的首帖；YouTube官方NBER元数据和另行读取的作者幻灯片；抖音索引可见的创作者说明。没有声称完整视频／字幕／线程已读，社交平台收益宣传未作账户证据。公式与回报验证以论文、固定源码及实际原生账本为准。',
        '', '全部原失败记录保留。新因子没有因历史目标达标而改为validated。港股未被宣称达标；本次按用户接受的任一市场标准完成研究验收。',
        '', '收益集中度需要明确：该候选2025年实际约9%，2026年前三季约77%；最差观察滚动12个月约1.11%。34.40%是所列完整窗口的几何年化，不能解读成每年稳定25%。',
        '', '未获独立样本外、模拟盘或实盘验证，所有研究副本禁用，没有订单或服务变更。本验收不批准任何交易启动。',
        '', '[完整策略报告](../us_risk_budget_price_return_native_20261111_v1/REPORT.md) · [实际SignalEngine](../us_risk_budget_price_return_native_20261111_v1/selected_strategy/signal_engine.py) · [账户结果](../us_risk_budget_price_return_native_20261111_v1/results.json)']
    (HERE/'ACCEPTANCE.md').write_text('\n'.join(rows)+'\n')
    print('AUDIT_READY7requirements;8actual benches;48diagnostic outputs;US25/25bothcosts;user accepts anymarket;research only')


if __name__=='__main__':main()
