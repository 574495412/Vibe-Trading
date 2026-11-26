# 五年研发资本／资产：原生输入覆盖未通过

本轮实现并验证OpenSourceAP RDcap的本地严格数据适配，未找到达标策略。
495家发行人、2019-03至2026-08共90个真实XNYS月末，完成44,550个年度披露
快照；原42个决策月生成1,778个有效因子值。每月原始覆盖32–51股，与约定下一
月价格收益标签共同可用31–51股，未达到事前冻结的每月至少50股门槛。
因此实际factor_analysis=0、资金账户=0、SQLite bench=0；CAGR和回撤未知，
不是零收益，也没有检验出原方法普遍无效。50%年化/25%回撤目标仍未完成。

固定来源为[RDcap Python](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/RDcap.py)
及同提交旧Stata、SignalDoc和GPL2。两次GitHub GET均200，Git blob精确一致；
三个既有来源参考复用，五次原生DocReader读取。没有执行下载代码或声称读完
Li2011论文。正向公式为当前及12/24/36/48个月前研发快照的1/.8/.6/.4/.2
加权和除以当前资产，仅保留源小市值三分位组。来源六月形成、12个月持有的
市值加权两尾组合与本地月度Top10/drop1及下一真实月末标签不同。

原生`annual_rd_capital_inputs`严格选最新已知年度及修订，使用准确的
ResearchAndDevelopmentExpense、330–400天USD区间、同申报资产点值、
acceptance+1h和550天年龄限制。五个研发输入分别在当年当月真实收盘时选择，
不用当前申报的比较年份替代，也不压缩缺失月份。缺失始终未知，观测零和负值
保留；这与源码缺失研发填零的惯例不同，差异在真实输入前已冻结。

Registry`core_rd_capital_small_proxy`先在全部有效市值代理上进行源pandas
qcut三分位，再应用研发历史和原基准资格掩码。市值仍是经核对的已披露股数乘
名义股价代理、固定2022美国495股，不能冒充原历史全市场/公司精确市值。
与旧单年研发／市值同属研发家族，202个有足够支持的缓存同行中最大平均绝对
Pearson为0.687877，正是该旧研发定义；另18个支持不足或缺失。低于去重阈值
不代表独立有效alpha。Core118=3upstream+109research+6validatedcrypto，只是
定义库存；本轮新增accepted股票alpha为0。

实际发现一个时钟差异：旧市值代理记录在收盘后五分钟。原生旧消费者按规则
拒绝在收盘提前使用；新独立接口`reported_proxy_close`仅从收盘前已可得的
选定股数、已核对的整数股本单位和当日收盘价重建新代理，保留原快照时刻。
16,885格数值与旧输入完全一致；MLM.US/2025-04-30的选定股数尚未可用，
明确丢为未知，不退回旧股数。重建不认证历史行情/SEC首次投递或原API版本。

验证：81项相关检查通过，135条既有时区warning保留；14次实际研究Registry
调用含三个完整未来扰动/截断探针。补充探针仅改变未来研发、保留资产和规模，
实际改变未来1,540/991/326个因子输出，过去结果完全不变。原始全字段同比例
扰动只证明单位缩放不变性，保留其局限，不冒充经济输出变化检验。

独立程序不调用原生财务选择器或Registry，重读44,550个原始年度选择、
89,100个财务字段单元、124,740个日历滞后单元及16,885个股数/时钟/市值
代理，核对1,778个因子值，最大标量误差0。真实SQLite稳定快照确认1个研究
因子记录disabled、0bench。原两项资金基准14份主要财务文件哈希保持不变。

所有准备与核验失败保留：第一次旧时钟输入拒绝；第二次“新旧代理应全相等”
假设被真实晚到MLM披露否定；独立审核的理想分位数边界与源pandas的浮点
percentile边界相差一个舍入步，审核按源实际语义修正，原生因子和门槛未改。
复制来源描述的初稿错误在真实输入前纠正，旧描述/辅助脚本仍在；原117核心
测试精确副本匹配旧GP封存哈希。没有重调缺失、规模分组、方向、权重或窗口。

没有新SEC、行情、分红或公司行动请求，没有订单、部署、服务变更、提交或
推送。当前股票池和窗口多次观察，不是独立样本外或生产资格。

主要证据：`protocol.json`、`input_verification_v3.json`、`screen_results.json`、
`proxy_clock_actual_difference.json`、`Registry_actual_future_verification.json`、
`independent_input_verification.json`、`strategy_store_snapshot.sqlite`、
`tests_final.log`、`results.json`和`evidence_manifest.json`。
