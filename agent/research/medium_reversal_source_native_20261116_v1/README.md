# 延后反转：MR原生筛选失败，LR为已有分量重复

新增第13–18个月收益反转的research定义，实际完成Registry及三次factor_analysis。
全42期、前21期、后21期均未通过冻结门槛。资金账户／实际bench新增均为0，
CAGR／最大回撤为null；没有反号、缩短历史、填零或修改组合权重救回失败。

| 区间 | IC均值 | IR | 正IC比例 | 有效期数 |
|---|---:|---:|---:|---:|
| 全42期 | -0.030532 | -0.1931 | 40.48% | 42 |
| 前21期 | -0.023873 | -0.1399 | 38.10% | 21 |
| 后21期 | -0.037191 | -0.2505 | 42.86% | 21 |

门槛为三个区间同时IC>0.03、IR>0.5、正IC比例>55%，至少24/12/12个日期，
每期至少50只股票具备因子及真实前瞻标签。
本轮共有19,706个有限MR分数，每月453–474股可评价；覆盖通过，预测失败。

## 固定来源与缺失值边界

[MRreversal.py](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/MRreversal.py)
和[LRreversal.py](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/LRreversal.py)
及旧Stata固定为提交9f053398c4995651d822e90d81526d0644c6f3e5；4次归档新HTTP均200，
Git blob SHA1均匹配固定完整树。8次原生DocReader覆盖四份源码、两条元数据及完整GPL2许可。
源码仅只读参考，未导入或执行。原De Bondt/Thaler1985论文全文未读取；
MR主表为2_likely／3_distant，不能称强复现或作者收益认证。

本地MR分数为负的几何累计收益：product(1+R[t-k], k=13..18)-1。
精确取六个日历月，不用126交易日或对缺月压缩行号。
来源Python将已观察但缺失的ret填0，六个原始值全缺失时再排除；旧Stata没有后者排除。
本地在观察结果前冻结为六个实际收益全部已知，缺失保持未知；未测试来源缺失填零分支。
这是明确的完整输入／价格收益适配，不能用本地失败否定原论文或CRSP全收益方法。

## 原生拥有模块与LR去重

新增lagged_reversal_inputs接口，复用原生momrev_monthly_inputs的完整XNYS月份、
过去37个月非普通事件边界与原基准资格；原函数未改。
第13–18个月是形成期，未改变原月度资金持有／换仓合同。
沿用已有纯拆股价格指数、非普通事件未知边界、固定2022美国495股，全部现金分红排除。
它与已有动量／反转机制相关，不因新增名称就成为独立经济来源。

LR源码的第13–36个月累计收益已是已有MomRev的连续老收益输入。
重新生成的原输入CSV与旧缓存SHA完全相同；20,625格产品核对，
源码反序求积舍入差最大7.11e-15，42期平均绝对Pearson为1。
因此LR没有另建Registry定义、没有FA、没有资金账户，也没有把其经济有效性标成失败或成功。
MR限定缓存去重比较209项、跳过13项，最大平均绝对Pearson 0.482007。
未触发>0.99只说明该缓存范围未查出完全重复，不证明独立alpha或覆盖整个Registry。

## 独立核验与保留失败

独立审计原始839,025个价格输入对应的40,095个月度股票状态，
不调用原生月线选择器或因子公式，重新逐日检查完整性、月末价、收益、事件与资格。
124,740格精确滞后输入、19,706个MR产品和20,625个LR产品核对，
MR最大误差0、LR最大误差7.11e-15。
3个真实截点分别扰动未来价格及事件，再截断实际数据；共7次原生输入生成、
1次主Registry计算及6次Registry前缀重算，过去输入与分数精确不变。
84行IC（包括重叠半段）及420个分组净值点独立核对，最大误差5.55e-17／4.44e-16；三份摘要精确一致。
分组净值不是扣费资金回报，独立核验不包含外置账户引擎。

34项相关测试通过，135条既有时区warning保留。首次1失败／33通过仅因错误提示未匹配
既有Boolean as-of eligibility约定，已在生成真实特征前修正；旧版本和失败日志保留。
首轮独立核验在SQLite读回处因closing名称被月末价变量遮蔽而退出；
verify.py和日志原样保留，verify_v2只限定contextlib.closing命名，全部金融检查未改，
未重跑主特征或原生FA。后续审计完整结束，差异修复收据单列。
隔离SQLite实为disabled、decay_horizon=252、bench_history=0；稳定备份切换DELETE并immutable只读核对。

## 保持的资金与验收合同

若通过才进入75/25原组合／MR信号、同掩码中性和原组合两类对照，标准及双倍成本共6账户。
本轮未触发hypothesis/config/SignalEngine/backtest/bench资金链，不把注册或预测诊断当成正式账户。
USD10,000、2023-04-03至2026-09-30、原42个月度决策、Top10/drop1、自适应预算0.5–1、
无杠杆整数股和原结算不变。佣金0.003是金额30bp／最低USD1、滑点10bp，压力全部双倍。
原真实下一XNYS月末标签为19–23交易日，区别于来源June／12个月组合及252周期描述。
core库存114=3upstream＋105research＋6validated crypto；新增有效股票alpha为0。
项目0.1.18、本地原生输入扩展与Registry/FA是实际执行路径，不冒称上游官方新增功能。

原34.40%年化／19.98%回撤基准14份资金文件哈希未变；上一轮RoE的591份内部封存文件未变。
净年化≥50%、最大回撤≤25%的目标仍未完成，反复观察窗口不是独立样本外。
没有新增行情、财务、分红或公司行动请求，没有订单、部署、推送或服务修改。

证据：[结果](results.json)、[协议](research_protocol.json)、[实际FA](screen_results.json)、
[独立核验](independent_verification.json)、[LR去重](runtime/analysis/LR_duplicate_admission.json)、
[SQLite读回](actual_store_readback.json)、[测试](test_receipt.json)、
[审计技术修复](audit_technical_correction.json)。
