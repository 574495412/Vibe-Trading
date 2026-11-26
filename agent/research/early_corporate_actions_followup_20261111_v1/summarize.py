"""Read verified native accounts into a source-backed retrospective research report."""
from collections import Counter
import json
from pathlib import Path
import pandas as pd
from common import HERE,BASE,ROOT,read,save,sha

FINANCIAL=['equity.csv','fills.jsonl','trades.csv','positions.csv','cash_account_journal.json','corporate_action_journal.json']

def main():
    out=BASE/'runtime/accounts_followup_v1';verified=read(out/'verified_followup.json');assert verified['attempts']==verified['actual_benches']==16 and verified['all_accounts_complete'];accounts=verified['completed_accounts'];lookup={r['key']:r for r in accounts}
    original_seal=read(BASE/'completion.json');assert all(sha(BASE/p)==h for p,h in original_seal['files'].items())
    prep=read(BASE/'runtime/inputs_followup_frozen/prepared.json');cfg=read(prep['markets']['US']['base_config']);oldprep=read(BASE/'runtime/inputs_v4/prepared.json');oldcfg=read(oldprep['markets']['US']['base_config']);old_events={(e['symbol'],e['date']):e for e in oldcfg['us_corporate_actions']};changes=[dict(before=old_events[e['symbol'],e['date']],after=e) for e in cfg['us_corporate_actions'] if old_events[e['symbol'],e['date']]!=e]
    assert len(changes)==49 and sum(c['after']['kind']=='dividend' for c in changes)==47
    for p,h in prep['source_and_input_hashes'].items():assert sha(p)==h
    equality=[]
    for policy in ['combined','momentum','acceleration','benchmark']:
        for cost in ['standard','stress']:
            gross=lookup[f'US_monthly_{policy}_{cost}_gross'];zero=lookup[f'US_monthly_{policy}_{cost}_zero']
            for name in FINANCIAL:assert (Path(gross['run_dir'])/'artifacts'/name).read_bytes()==(Path(zero['run_dir'])/'artifacts'/name).read_bytes(),(policy,cost,name)
            equality.append(dict(policy=policy,cost=cost,files=FINANCIAL,byte_equal=True))
    preflight=read(BASE/'runtime/preflight_v12/verified_followup.json')
    for row in preflight['completed_accounts']:
        other=lookup[row['key']]
        for name in FINANCIAL:assert (Path(row['run_dir'])/'artifacts'/name).read_bytes()==(Path(other['run_dir'])/'artifacts'/name).read_bytes(),(row['key'],name)
    spy_checks=[]
    for row in accounts:
        if row['policy']!='benchmark':continue
        original=next(r for r in read(BASE/'runtime/accounts_v3/accounts.json') if r['key']==row['key']);a=Path(row['run_dir'])/'artifacts';b=Path(original['run_dir'])/'artifacts'
        for name in ['fills.jsonl','trades.csv','cash_account_journal.json','corporate_action_journal.json']:assert (a/name).read_bytes()==(b/name).read_bytes(),name
        x=pd.read_csv(a/'equity.csv',index_col=0);y=pd.read_csv(b/'equity.csv',index_col=0);assert x[['ret','equity','drawdown']].equals(y[['ret','equity','drawdown']])
        spy_checks.append(dict(key=row['key'],account_NAV_cash_fills_unchanged=True,implicit_benchmark_display_excluded=True))
    deliveries=[];splits=[]
    for row in accounts:
        a=Path(row['run_dir'])/'artifacts';actions=read(a/'corporate_action_journal.json');fills=[json.loads(s) for s in (a/'fills.jsonl').read_text().splitlines()];targets=pd.read_csv(a/'target_positions.csv',index_col=0)
        assert (targets['VSCO.US']==0).all()
        if row['policy']=='momentum':
            (event,)=[x for x in actions if x.get('child')=='VSCO.US'];(fill,)=[x for x in fills if x['symbol']=='VSCO.US'];assert event['kind']=='distribution' and event['date']=='2021-08-03' and event['ratio']==1/3 and event['parent_shares_unchanged']
            assert fill['timestamp'][:10]=='2021-08-04' and fill['reason']=='modeled_delivered_share_sale' and abs(fill['signed_quantity']+event['held_size']/3)<1e-10
            slip=read(Path(row['run_dir'])/'config.json')['slippage_us'];assert abs(fill['execution_price']-61.44*(1-slip))<1e-9
            deliveries.append(dict(key=row['key'],parent_quantity=event['held_size'],child_quantity=event['held_size']/3,liquidation=fill,child_ever_selected=False,actual_child_holding_sessions=1,broker_delivery_certified=False,native_holding_bars_inherits_parent_metadata=True))
        for e in actions:
            if e['symbol']=='FTNT.US':assert e['kind']=='split' and e['ratio']==5;splits.append(dict(key=row['key'],action=e))
    assert len(deliveries)==4 and splits
    previous=[read(BASE/f'runtime/preflight_v{n}/verified_followup.json') for n in range(4,13)];assert sum(v['attempts'] for v in previous)==27
    diagnostics=read(BASE/'screen_summary.json');all_diag=[r for r in diagnostics['results'] if r['split']=='all'];combined=next(r['result'] for r in all_diag if r['factor']=='combined');factor_gate=abs(combined['ic_mean'])>.03 and abs(combined['ir'])>.5
    assert not factor_gate
    benchmark={r['cost']:r for r in accounts if r['policy']=='benchmark' and r['claim']=='zero'}
    economic={p:all(r['calendar_cagr']>benchmark[r['cost']]['calendar_cagr'] and r['max_drawdown']>=-.35 for r in accounts if r['policy']==p) for p in ['combined','momentum','acceleration']}
    summary=dict(scope='Completed frozen 2021-2022 native historical account research increment; broader research goal remains active',official_tool_chain='Registry / factor_analysis then hypothesis / configuration / SignalEngine / native backtest / LinkAutopilotBacktest / actual SQLite bench readback. US cash, allocation and corporate-action contracts are local extensions, not upstream Qlib return reproduction.',head='915f2713e2d5476a26663c69f32c5a9a1d4bea64',period=['2021-01-04','2022-12-30'],initial_cash_usd=10000,cohort='495 fixed2022 securities applied before cohort formation; retrospective survival-conditioned reference',source_amendment_count=49,cash_events=47,new_cash_unknowns_resolved=33,existing_cash_contracts_upgraded=14,new_share_contracts=2,source_changes=changes,remaining_catalog_unknowns=Counter(e['reason'] for e in cfg['us_corporate_actions'] if e['kind']=='unsupported'),held_path_material_unknowns_in_completed_accounts=0,preflights=dict(attempts=27,completed=sum(v['actual_benches'] for v in previous),failed=sum(len(v['failed_accounts']) for v in previous),failed_returns='UNKNOWN',prior_seal_unchanged=True),full_matrix=verified,financial_scenario_equality=equality,final_preflight_financial_parity=True,explicit_SPY_account_parity=spy_checks,deliveries=deliveries,FTNT_splits=splits,factor_analysis=dict(calls=18,decisions=24,original_conservative_label_mask_unchanged=True,censored_cells=1271,all_period=all_diag,combined_predictive_gate=factor_gate),frozen_descriptive_economic_gate=economic,source_vintage_certified=False,stock_level_capacity_certified=False,broker_custody_payment_certified=False,independent_oos=False,production_eligible=False,broader_goal_complete=False,orders_submitted=0,services_changed=0,tests='40 relevant native contract tests passed; native account scalar and target audits passed for all16',frozen_inputs=str(BASE/'runtime/inputs_followup_frozen/prepared.json'),frozen_inputs_sha256=sha(BASE/'runtime/inputs_followup_frozen/prepared.json'))
    save(HERE/'summary.json',summary)
    names={'combined':'动量 加速度 申报反应组合','momentum':'纯动量','acceleration':'动量 加速度价格臂','benchmark':'SPY 独立现金账户'}
    table=['| 策略 | 标准成本年化 | 标准最大回撤 | 双倍成本年化 | 双倍成本最大回撤 |','|---|---:|---:|---:|---:|']
    for policy in names:
        s=lookup[f'US_monthly_{policy}_standard_zero'];t=lookup[f'US_monthly_{policy}_stress_zero'];table.append(f"| {names[policy]} | {s['calendar_cagr']:.2%} | {s['max_drawdown']:.2%} | {t['calendar_cagr']:.2%} | {t['max_drawdown']:.2%} |")
    text='\n'.join(['# 港美股因子研究的美股早期账户复核','', '本轮补充数据后，冻结的美股多因子组合及对照已完成 2021 年 1 月 4 日至 2022 年 12 月 30 日的 16 个原生账户回测，全部取得实际 bench 记录并通过现金、持仓和净值核对。组合收益低于纯动量，回撤更小。组合 IC 为 0.015417、IR 为 0.1001，未达到项目因子有效性门槛，维持研究状态。','', '## 历史净收益比较','', *table,'','年化统一按实际日历跨度计算；最大回撤为原生净值序列峰谷跌幅。初始资金 USD 10,000，月末决策、下一交易日开盘执行，Top10 等权且每月最多一次自主替换，整股、现金及结算约束沿用冻结协议。标准佣金 30bp、每笔最低 USD1、滑点 10bp；压力情景将费用和滑点加倍。gross 与 zero 是未知付款日权利的估值情景，不是两种税率；本轮各策略同成本的六类财务文件逐字节一致。比较基准是独立 SPY 账户，新增子股数据源可能改变隐含 benchmark 显示，不能据此替代 SPY 账户。','', '该股票池形成于 2022 年，向前应用到 2021 年存在存续及构成条件；这些数据不能视为当时可投资股票池或独立样本外验证。此次只修复源数据，不调因子、权重、换仓或风险参数。原始旧协议中的“早期账户待数据”说明由本轮完成状态补充，旧协议与失败记录保持原样。','', '## 数据补充与权益合约','', '新增或升级 47 笔分红事件，其中 33 笔解除未知现金事件、14 笔升级已有合约；另补齐 BBWI 分拆和 FTNT 拆股。Devon 按固定与浮动部分合计，同一登记日及付款日的 2021 年第一季度两次声明合计 USD0.30；EOG 普通分红和特别分红分别登记。Pioneer 的两笔分红采用原始 SEC 10-Q 正文，并核对具体 accession 的接受时间加一小时。其他日期声明采用纽约日末加一小时的保守条件时钟，不能认证历史源版本或传播时点。','', 'BBWI 依据 [原始分拆文件](https://investors.bbwinc.com/static-files/c31a5a74-b003-483e-979a-2aff0c2a9001) 每三股母股分配一股 VSCO，母股数量不变；未把价格调整因子 1.237 当作法律股数。VSCO 使用原生 LongbridgeLoader 取得真实未复权日线，357 条原始记录保留；9 月 10 日存在开盘高于最高价的异常。账户仅接入 8 月 3 日入账与 8 月 4 日处置两个有效交易日，子股所有选股分数均为空、目标仓位始终为零。','', '子股按既有本地现金账户模型在生效日到账、次日出售，包括小数股。该模型未认证实际托管交付或发行人的碎股现金处置收入。原生子股 holding_bars 继承母股入场元数据，不能当作子股实际持有期；本轮从交付和出售日期确认持有一个交易日。FTNT 以 [发行人公告](https://www.fortinet.com/corporate/about-us/newsroom/press-releases/2022/fortinet-announces-five-for-one-stock-split) 及 6 月 22 日 OCC 调整文件核对五比一拆股与 6 月 23 日生效日。','', '全库仍有 1,250 个现金事件和 26 个价格调整事件未确认；完成账户的实际持仓路径未触发它们。保留的 58 笔复杂现金单位问题仍然未知，没有用零分红、剔除股票或补写价格绕过。源文件是当前抓取的历史披露，旧价格单位重建、股票级容量和券商付款仍无认证。','', '## 原生流程与保留证据','', '执行链为 Registry 和 factor_analysis，然后 hypothesis、configuration、SignalEngine、native backtest、LinkAutopilotBacktest、SQLite bench 读回。组合、申报窗口、持仓替换和美股权益账户使用项目本地扩展，不代表上游标准支持或 Qlib／论文原策略收益复现。18 次因子诊断与原先 1,271 个保守屏蔽标签保持冻结，不能把净收益较好解释为已经取得稳定 IC。','', '数据修复期间共保留 27 个预检账户尝试：9 个完整、18 个因实际持有的未确认事件中止；失败前缀收益不作为策略业绩。完整矩阵新增 16 个成功账户，全部逐日核对目标、权益、现金和净值，实际 bench 数为 16；相关原生合约测试 40 项通过。预检和完整矩阵共 73 个孤立研究因子／策略注册均已禁用，未改变交易服务或账户。旧报告封存的 25 个文件哈希未变，原有 48 个尝试及失败记录保留。','', '完整机器证据见 [summary.json](summary.json)，其中包含源文件哈希、账户目录、实际 bench、现金审计误差、分拆交付及出售记录、对照一致性和未解决目录。此次完成的是早期历史账户复核；独立验证、港股及其他方向的后续研究、真实托管与前向执行仍不由本轮替代。',''])
    (HERE/'README.md').write_text(text)
    save(HERE/'completion.json',dict(scope='Frozen early historical native research increment completed',files={p.name:sha(p) for p in sorted(HERE.iterdir()) if p.is_file() and p.name!='completion.json'},full_native_accounts=16,actual_benches=16,all_isolated_artifacts_disabled=True,source_and_financial_parity_verified=True,independent_oos=False,production_eligible=False,broader_goal_complete=False,orders_submitted=0,services_changed=0))
    print('SUMMARY_SEALED',len(changes),'source amendments',len(accounts),'native accounts',flush=True)

if __name__=='__main__':main()
