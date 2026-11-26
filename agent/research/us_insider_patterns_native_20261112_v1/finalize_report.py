"""Report only authoritative complete native accounts; keep source failures unknown."""
from pathlib import Path
from datetime import datetime,timezone
from common import HERE,ROOT,read,save,sha
r=read(HERE/'results.json');v=read(HERE/'independent_pattern_verification.json');p=read(HERE/'protocol.json')
assert r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==6
assert len(r['failed_accounts'])==2 and r['selected_new_candidate'] is None
save(HERE/'native_gap_bdx.json',dict(observed_at=datetime.now(timezone.utc).isoformat(),status='REQUIRED_NATIVE_INTEGRATION_NOT_IMPLEMENTED_OR_ADMITTED',actual_error='UNRESOLVED_MATERIAL_ACTION:BDX.US:2026-02-10:PRICE_FACTOR_HAS_NO_SHARE_ENTITLEMENT',owner='agent/backtest/engines/us_cash_account.py:before_rebalance_bar',affected_runs=[dict(run_dir=a['run_dir'],artifact_id=a['artifact_id'],cost=a['cost'],status='failed',initial_benches=0,complete_window_returns=None) for a in r['failed_accounts']],
 primary_source_observed_in_browser='https://investors.bd.com/sec-filings/all-sec-filings/content/0001193125-26-042827/d104936d8k.htm',
 observed_original_terms='BDparent retained;SpinCo distributed then merged into Waters;original8K states0.135343148384084WAT perSpinCo share,not rounded0.135. Company4billion payment is not shareholder cash.',
 additional_primary_due_bill_source='https://d1io3yog0oux5.cloudfront.net/_f93a7190cb6900995fce2a9b01ac0b4e/bd/news/2026-01-27_BD_Announces_Record_Date_for_the_Spin_Off_of_its_932.pdf',
 not_admitted=['No original acceptance/ex-date/entitlement/source hash package validated','Due-bill entitlement and held shares across record/ex dates not reconciled','Parent-retaining distribution is not the existing parent-removing stock-merger contract','Exact rational whole-child delivery,fractional unpaid proceeds and no-double-credit validation required','No new share entitlement inferred from a quote-adjustment factor','No registry score,eligibility,quote,allocation or financial-rule rescue authorized by this gap'],
 next_native_work='Separate native parent-retaining stock-distribution contract with dated entitlement,source acceptance/known clock,exact ratio and unknown fractional cash handling;then a new unchanged-score follow-up batch. Keep these2failed attempts as UNKNOWN even if a later follow-up completes.',
 current_factor_predictive_gate='Failed independently of the material-action gap;do not promote current proxy or change its sign/window/weights',orders_submitted=0,services_changed=0))
rows=[]
by={(a['policy'],a['cost']):a for a in r['accounts']}
for name,label in [('baseline','原组合基准'),('all_buyers','全部已分类买入者对照'),('blend','75/25非例行买入者组合')]:
 a=by[name,'standard'];b=by[name,'stress'];rows.append(f"|{label}|{a['calendar_cagr']:.2%}|{abs(a['max_drawdown']):.2%}|{b['calendar_cagr']:.2%}|{abs(b['max_drawdown']):.2%}|")
text='''# SEC 内部人交易模式：原生研究结果

目标仍为完整可比账户窗口内，扣费日历年化至少50%、最大回撤不超过25%。本轮没有达标候选：固定75/25组合低于原基准，原始非例行买入者因子没有通过预测门槛；其直接策略的两次账户回测另因原生BDX事件缺口而未完成，完整窗口收益为UNKNOWN。

## 原生账户结果

资金USD10000，固定2022美股495证券，2023-04-03至2026-09-30，月度Top10/dropout1，原有adaptive预算，无杠杆、整股、现金交收、不计任何现金分红。标准成本为30bp佣金/最低USD1及10bp滑点；压力成本全部加倍。未知现金应收和既有事件处理与原对照一致。

|方案|标准净年化|最大回撤|压力净年化|最大回撤|
|---|---:|---:|---:|---:|
'''+ '\n'.join(rows)+'''
|非例行买入者直接策略|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|

8次原生完整流程尝试：6次成功及6条实际SQLite initial bench，2次失败、无bench、无完整净值文件。两个基准的净值、持仓、目标与原账户逐值精确一致。所有9个隔离研究克隆已通过原生SDM禁用。没有订单、部署或运行服务变更。失败源策略不使用截断净值、外部模拟器或删除BDX来补成成功。

## 来源与固定方法

[Cohen/Malloy/Pomorski原始论文](https://dash.harvard.edu/server/api/core/bitstreams/7312037e-2b77-6bd4-e053-0100007fdf3b/content)的II.Data、脚注11、AppendixTableA1与ExhibitA1支持本轮方法选择。使用滚动附录变体：此前三个日历年每年均有交易才重新分类；三年有共同交易月份为routine，否则为nonroutine；历史不足时仅保留此前已观察到的分类，初始未知。不是主表的routine吸收状态，也不是按当笔交易月份分类。年度分类只读Jan1之前可见的历史，交易按交易年份分类，迟报不得借用较晚年度的分类。

[Quiver脚本固定版本](https://github.com/QuiverQuant/quiver-api-tutorials/blob/b3e629a0dfac943952535357e267bda0f60babc3/strategies/insider_buying_monthly.py)提供三个月申报窗口和买入者聚合的参考。本地固定特征为log1p(非例行原始P代码买入者的唯一报告CIK数量)，正方向；对照包括同一有限输入掩码上的例行买入者；组合为75%原基准百分位加25%特征百分位，特征未知时该部分使用基准百分位。每个窗口截至前一日历月末，再在原有月末决策收盘后执行下一交易日开盘。

这是本地独立适配，不是论文或Quiver账户复现。论文排除私下交易，SEC的P/S代码包含私下交易；CIK可以是机构，未认证为自然人；非衍生证券类别未完全映射到普通股，当前定义是发行人整体特征，广播到预先关联的价格证券。没有使用金额、币种或价格精度来排名。旧论文全文未宣称全部读完。

## 原生输入与独立核验

原生本地扩展`backtest.loaders.sec_insider_patterns`使用31个原始SEC季度档案（2019Q1—2026Q3），在上一轮27个季度基础上补2019年，供首批2022年交易分类。交易与申报表保持many-to-one，联合申报不展开成独立买入。Form4/A、无效与联合P/S记录从当时可见时钟起隔离相关报告主体；无主体现可识别的修订隔离发行人及已知关联主体。窗口内任何不确定/未分类买入使该发行人特征未知。修订检查覆盖信号与实际决策之间的延迟，不将缺失当零。

独立stdlib原始TSV解析核对5,659,925行，903,473条原始P/S记录、25,586条修订元数据、258,076条年度主体状态以及20,916个发行人窗口计数全部一致。16,711个发行人窗口可计算，262个有正的非例行买入者数量。独立实现核验仍使用相同源字节，不等于独立数据源认证。当前季度提取版本及申报日纽约EOD+1h时钟并不认证历史首次可见时间。

35项针对性测试通过，覆盖原生档案读取、年度滚动/历史不足/跨发行人主体/迟报/修订/联合持有/未来扰动及Registry契约。真实源历史截断到2024年末后，较早年度状态和窗口计数逐值精确不变。Registry复算32,438个有限公式值。核心Registry现72项，research63项。

初次输入适配曾将基准分数作为未参与公式计算的close形状上下文，已在任何金融账户运行前改用实际经济收盘价。初版和修正版四组分数CSV逐字节相同，所有源、输出和等价证明保留。两次分别执行15个原生factor_analysis调用，共30次调用、15组唯一诊断；不将重复调用夸大为更多假设。初始测试的3个失败及修复记录也保留。

## 预测结论与剩余缺口

完整42个月诊断：非例行数量IC0.000266、IR0.0045；全部已分类数量IC-0.005722、IR-0.0985；75/25组合IC0.021624、IR0.1576。均未通过预设IC>=0.03、IR>=0.5和正IC比例>=0.55门槛。直接信号有大量零值及并列，保留原生确定性排序，不根据结果修改并列规则。

源策略的标准/压力账户均在BDX.US2026-02-10的`PRICE_FACTOR_HAS_NO_SHARE_ENTITLEMENT`处终止。原生持仓事件检查拒绝未解决的股票权益，未生成完整收益。`native_gap_bdx.json`指出原生owner和后续必须完成的保留母股、分配子股、due-bill与零碎现金契约；当前没有把近似换股比例或价格调整因子当作已验证权益输入。后续集成应是新批次，并保留这两次UNKNOWN。

保留本轮预测失败、完成账户的经济失败与未完成账户的不确定性。目标保持active，不凭较短窗口、参数微调、增加杠杆或改变分红口径宣称成功。所有历史已观察，无独立OOS或实盘资格。

证据：[protocol.json](protocol.json)、[independent_pattern_verification.json](independent_pattern_verification.json)、[screen_summary.json](screen_summary.json)、[results.json](results.json)、[native_gap_bdx.json](native_gap_bdx.json)、[evidence_manifest.json](evidence_manifest.json)。
'''
(HERE/'README.md').write_text(text)
m=dict(checkpoint='NATIVE_ROLLING_ENTITY_PATTERN_FACTOR_AND_MATCHED_ACCOUNTS',official_quarters=31,**v,core_registry_count=72,core_research_stage_count=63,new_factor_registrations=1,native_factor_analysis_calls_executed=30,canonical_diagnostic_calls=15,new_native_account_attempts=8,new_successful_native_accounts=6,new_initial_benches=6,unknown_native_accounts=2,exact_original_baseline_replicas=2,isolated_artifacts_disabled=9,tests_passed=35,raw_predictive_gates_failed=True,completed_new_candidates_failed_50_25=True,source_direct_economics='UNKNOWN_NATIVE_MATERIAL_ACTION',goal_complete=False,production_eligible=False,orders_submitted=0,services_changed=0,new_market_requests=0,new_dividend_requests=0)
save(HERE/'milestones.json',m)
save(HERE.parent/'multifactor_50_rd_20261111_v1/progress_insider_patterns_20261112.json',dict(status='ACTIVE_TARGET_NOT_REACHED',study=str(HERE),milestones_sha256=sha(HERE/'milestones.json'),new_mechanism='CodedP/Sreporting-CIKrollingannualpattern',standard_blend_calendar_cagr=by['blend','standard']['calendar_cagr'],standard_blend_drawdown=by['blend','standard']['max_drawdown'],baseline_cagr=by['baseline','standard']['calendar_cagr'],native_source_unknown=2,next_required_boundary='BDXnative parent-retaining distribution integration before any full direct-source economics;current frozen source predictive failure remains',no_strategy_or_parameter_rescue=True))
print('REPORTED_NATIVE_INSIDE_PATTERNS_6_SUCCESS_2_UNKNOWN',flush=True)
