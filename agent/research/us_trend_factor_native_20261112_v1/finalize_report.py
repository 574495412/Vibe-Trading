"""Report the frozen source adaptation and preserve all input/economic failures."""
from common import HERE,ROOT,read,save,sha
from pathlib import Path
r=read(HERE/'results.json');v=read(HERE/'independent_verification.json');s=read(HERE/'screen_summary.json');audit=read(HERE/'score_alias_and_correlation_audit.json')
assert r['actual_successful_native_accounts']==r['actual_initial_bench_rows']==8 and r['selected_new_candidate'] is None
by={(a['policy'],a['cost']):a for a in r['accounts']};rows=[]
for name,label in [('baseline','原组合基准'),('coverage_control','同有效掩码的基准对照'),('trend_source','TrendFactor适配'),('blend','75/25组合')]:
 a=by[name,'standard'];b=by[name,'stress'];rows.append(f"|{label}|{a['calendar_cagr']:.2%}|{abs(a['max_drawdown']):.2%}|{b['calendar_cagr']:.2%}|{abs(b['max_drawdown']):.2%}|")
text='''# 多周期均价趋势预测：原生研究结果

本轮新增一个基于成熟开源实现的趋势预测适配，完成原生Registry、factor_analysis及hypothesis/config/SignalEngine/backtest/实际SQLite initial bench链。原始预测门槛和50%年化/25%回撤目标均未通过，保留原基准及全部失败，不改变符号、周期、权重或费用补救。

## 完整账户结果

固定2022美股495证券、USD10000、2023-04-03至2026-09-30、月度Top10/dropout1、原adaptive预算、整股、现金交收、无杠杆、排除全部现金分红。标准成本30bp佣金/最低USD1及10bp滑点，压力成本全部加倍；未知现金应收沿用zero场景。直接趋势策略及其覆盖对照的有限分数掩码完全一致，组合沿用原基准有限输入掩码。

|方案|标准净年化|最大回撤|压力净年化|最大回撤|
|---|---:|---:|---:|---:|
'''+ '\n'.join(rows)+'''

8个完整原生账户及8条实际initial bench完成，两个基准的净值、持仓权重、目标与原账户精确一致。现金/净值/成交及独立目标核验均通过，全部9个隔离研究克隆已通过原生SDM禁用。没有订单、部署或运行服务变更。

覆盖对照低于原基准，说明输入窗口可用范围本身有经济影响；趋势策略又低于同掩码对照，不能把这一差异全部解释为数据缺失。75/25组合年化33.10%、回撤22.97%，相对原34.40%/19.98%没有增益。以上是明确成本及未知款项假设下的历史研究账户，不是经券商确认的实际收益。

## 来源、固定方法与差异

[OpenSourceAP/CrossSection的固定TrendFactor实现](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/TrendFactor.py)固定在9f053398c4995651d822e90d81526d0644c6f3e5。[论文DOI及摘要](https://doi.org/10.1016/j.jfineco.2016.01.029)讨论跨短、中、长期均价信息；没有声称读完论文全文。实际构造及被调用横截面回归辅助逻辑已审阅，源码、SignalDoc和GPLv2许可原文保留；没有执行、导入或复制其GPL代码到产品，原生新增逻辑为独立数学实现。

固定11个观测长度：3、5、10、20、50、100、200、400、600、800、1000。特征是已有连续价格窗口均价除以当期收盘价；原Python允许min1初始部分历史，本轮保持这一点，不假称每个1000日特征都有四年历史。每月在横截面拟合下月收益对这些特征的OLS，拟合包括截距；预测时仅把此前12个日历月、标签已结束的系数均值乘以当期特征求和，不加入截距。常数列/共线列按固定规范省略为0系数，失败回归保持未知，不能把常数预测变成字母顺序选股。

源码头部提到20日收益和成交量，但实际实现使用上述11种均价，不据头部文字采集成交量。Python实际是shift1再rolling12；代码注释的13月区间不是本轮规则。被调用asrol辅助函数另行复核确认按L个观测值滚动、min1；该后续复核未改变本轮规则或结果。

本地训练使用不含普通现金分红的拆股单位价格收益，发行人集合为固定2022美股495证券，名义月末价至少USD5；不冒充CRSP含现金分红RET、全市场NYSE市值分位及原始普通股代码过滤。原纸面多空分位组合与本轮现金多头Top10/dropout账户也不同。本轮不是原论文或OpenSourceAP数据账户的精确复现。

[已核对的EarningsStreak源码](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/EarningsStreak.py)依赖IBES实际值及一致预期，不能用现有SEC EPS增长冒充；没有实现或注册该方向。

## 原生接口及因果性

本地输入owner为`backtest.loaders.trend_ma_inputs`，只提供形成期特征、价格标签和可用性，不计算账户利润。名义报价乘以截至当日的累积纯股数拆分比例，保持同股数单位；已存在的原生纯拆股契约优先，预热期整数正向供应商事件仅沿用既有研究假设，不声称法律权益全部认证。不能将其他供应商价格调整因子当股数比率。跨未解决/非普通事件或内部缺失日的窗口保持未知，日期不压缩。初始已有历史可部分使用，区别于内部缺口。

原生`src.quantlib.trend_forecast`负责逐月横截面OLS及此前12个日历行的系数均值。当前预测是否可用不依赖当期尚未结束的目标收益。Registry`core_equity_trend_forecast`仅读取当期特征与已准入的滞后系数，不把未来标签声明为当前必须的依赖。较早结果在修改未来特征、标签和训练资格，以及截短到2024年末时，均逐值精确不变。

## 数据覆盖、核对与失败记录

首版适配误用了只覆盖2023-03-31起账户期的裁剪报价，无法为首期预测提供此前12个月系数；退化预测检查在任何预测诊断/金融账户运行前拦下。保留原输入、日志、代码和冻结版本，没有跳过开头月份或缩短账户窗口。后续输入准入记录补上已缓存的2020年起完整名义价格，策略规则不变，没有新增市场或分红请求。

全历史名义价格与原账户报价重叠区间最大相对差异约2.22e-16；实际用于成交的原报价字符串全部保留。81个月、80个成功截面回归覆盖完整预热与评估区间。原42个决策点中，直接趋势输入每月最少453只可用；4275个已准入的1000日特征只有部分初始历史。该可用性限制是规则的一部分，没有据收益选择删除证券。

21项相关测试通过。独立fsum/原始价格窗口路径核验441045个形成特征及39600个训练标签；独立statsmodels OLS核验80个月880个斜率、891个平滑系数及40095个预测值。最大特征/预测误差约1.8e-15/1.3e-15，斜率逐值一致。这是同源字节的独立实现核验，不是独立数据源或独立OOS认证。实际报价重叠、标签月份及成熟时钟另有记录。

新信号字段与旧研究的blend字段使用显式别名，避免静默读取旧组合。83160个分数字段逐值核对，8份实际生成的SignalEngine字段也逐份核验。原始报告主体source字段有结构化dict，首版源引用去重报错也保留；只做来源引用序列化修正，没有改动事件或结果规则。

## 预测结论及边界

15次原生factor_analysis覆盖5组分数×全期/前21月/后21月。全期趋势IC0.012038、IR0.0662；组合IC0.023708、IR0.1615，均未通过预设IC>=0.03、IR>=0.5及正IC比例>=0.55。正向等均价仅为诊断对照，没有看见负IC后反转方向。

趋势分数与原基准的平均横截面秩相关约0.1654，未出现绝对相关>.99的近重复月份；这不证明独立alpha。当前Registry73项，其中research64项。数据为当前版本、价格单位部分依赖已声明研究模型、长窗口初期部分覆盖，全部历史已观察；无独立OOS、纸盘或实盘资格。

原Ridge/树模型/Clenow/内部人及所有其他历史失败不变。50%年化/25%回撤总目标保持active，当前原基准继续保留。

证据：[protocol.json](protocol.json)、[warmup_admission.json](warmup_admission.json)、[independent_verification.json](independent_verification.json)、[screen_summary.json](screen_summary.json)、[score_alias_and_correlation_audit.json](score_alias_and_correlation_audit.json)、[results.json](results.json)、[evidence_manifest.json](evidence_manifest.json)。
'''
(HERE/'README.md').write_text(text)
save(HERE/'source_method_notes.json',dict(source_commit='9f053398c4995651d822e90d81526d0644c6f3e5',source_license='GPLv2 retained;no import/copy/execution',reviewed_scope='Actual MAconstruction and called crosssectional regression helpers;DOIabstract,not fullpublishedpaper;asrolLrowboundary confirmed after batch without changes',unimplemented_IBES_EarningsStreak=True,price_return_not_CRSP_totalreturn=True,partial_histories_as_pinned_python=True,old_all_constant_guard_failed_input_preserved=True,no_parameter_rescue=True))
m=dict(checkpoint='PINNED_MOVING_AVERAGE_TREND_FORECAST_NATIVE_FALSIFICATION',tests_passed=21,new_registry_definitions=1,core_registry_count=73,core_research_stage_count=64,canonical_months=81,successful_cross_sectional_regressions=80,native_factor_analysis_calls=15,new_native_accounts=8,actual_initial_benches=8,isolated_artifacts_disabled=9,exact_original_baseline_replicas=2,independent_formation_cells=v['independent_formation_cells'],independent_training_label_cells=v['training_price_return_cells'],independent_OLS_slope_cells=v['OLS_slope_cells'],independent_smoothed_slope_cells=v['smoothed_slope_cells'],independent_forecast_cells=v['forecast_cells'],score_alias_cells_exact=audit['source_score_cells_exactly_checked'],raw_predictive_gate_failed=True,all_candidates_failed_50_25=True,goal_complete=False,production_eligible=False,orders_submitted=0,services_changed=0,new_market_requests=0,new_dividend_requests=0)
save(HERE/'milestones.json',m)
save(HERE.parent/'multifactor_50_rd_20261111_v1/progress_trend_factor_20261112.json',dict(status='ACTIVE_TARGET_NOT_REACHED',study=str(HERE),milestones_sha256=sha(HERE/'milestones.json'),standard_trend_calendar_cagr=by['trend_source','standard']['calendar_cagr'],standard_blend_calendar_cagr=by['blend','standard']['calendar_cagr'],baseline_calendar_cagr=by['baseline','standard']['calendar_cagr'],predictive_rejected=True,source_input_failures_preserved=True,old_failures_retained=True))
print('REPORTED_TREND_FORECAST_REJECTION',flush=True)
