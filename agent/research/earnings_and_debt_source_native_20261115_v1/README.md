# 盈利连续性与债务发行：原生输入未准入，预测及收益尚未测试

本轮固定并阅读两项 OpenSourceAP 信号的完整 Python/旧 Stata 源码、SignalDoc 和 GPL-2.0 许可证，提交为 `9f053398c4995651d822e90d81526d0644c6f3e5`。四次新 HTTP 均 200、Git blob SHA1 与既有固定完整树一致；三个来源参考复用。没有执行下载代码，也没有因增加定义就计为新有效因子。

| 来源候选 | 核对结论 | 本地状态 |
|---|---|---|
| [NumEarnIncrease](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/NumEarnIncrease.py) | 月度季节性利润变化的 1–8 边界分支；来源文档明确标为较远复现，不是普通直觉计数 | 母公司持续经营利润数据适配未通过原生输入门槛 |
| [DebtIssuance](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/DebtIssuance.py) | 原方向为负，年度长期债务**总发行**指示值，另有普通股账面权益/BM 和 share-code 过滤 | 原义过滤数据不足，未生成因子 |

## 来源规则与字段口径

盈利源码用 `chearn=IBQ−IBQ_lag12m`，再查看 3 至 24 个月前的变化。缺失变化在源比较中被视为正；当前到 24 月前九个变化全部为正时，源程序仍保留默认 0，并不返回通常理解的封顶 8。这些规则被记录，未按直觉更正。原论文全文未读；SignalDoc 本身也说明信号并非精确对应原论文的一条公式。

在任何新快照、分数或结果前，另行冻结一个明确的本地数据适配：只用归属于母公司的持续经营税后利润 `IncomeLossFromContinuingOperations`，不用含少数股东部分的字段、EPS 或 NetIncomeLoss。所有十三个 0/3/.../36 月历史输入必须真实可得；缺失不变成零或正向经济证据。只有完整输入上的源码边界分支被实现。这不等于 Compustat IBQ、原季度可得性或原论文组合复现。

债务源码的缺失发行额分支会返回 0，但 SEC 没有字段不能证明没有发行。501 家原始缓存中，389 家存在长期债务总发行标签；普通股账面权益 `CommonStockholdersEquity` 仅七家，已低于冻结的每月 50 股门槛。总股东权益、普通股面值、净债务或净发行费用字段均未被偷偷替代为源字段。原方法的本地预测力仍未测试。

## 实际原生输入与拒绝

原生拥有模块新增 `sec_quarterly_income`，复用原生季度最新可得/183 天年龄规则。按同 accession/form/filed、当前报告期、直接 75–105 天 USD 季度检查，保留零和负利润；新 10-Q 缺失使旧值失效，不合成第四季。Registry 新增 `core_parent_continuing_income_streak` 的 research 数学定义。

重建 498 个发行人、2020-03 至 2026-08 的 78 个真实 NYSE 月末，共 38,844 个快照；17,760 条季度记录中 2,630 条有已知原义字段。原始元数据错误为零。87 个具备真实未来字段的发行人探针扰动 1,446 条未来事实，并截断未来元数据，过去选择精确不变；不是声称全部发行人都有真实未来扰动。

原 42 个决策月、495 股共 20,790 个单元。全部历史输入可得的原始单元只有 831 个；再施加原基准资格后为 826 个，每月仅 7–29 股，全部低于冻结 50 股门槛。原生 Registry 的一次真实计算以 `output >95% NaN (nan_ratio=0.960)` 拒绝，精确输入缺失率约 96.0029%。未调用未受支持的独立计算来绕过拒绝，也未放宽历史、缺失或 Registry 阈值。

因此 **factor_analysis=0、账户=0、bench=0，年化与回撤均未知**。这属于输入不准入，不是零收益、原方法失效或已经通过预测力检验。一个隔离 SDM 因子定义按真实理由 disabled，SQLite 稳定快照确认零 bench。Core 库现在有 100 个定义（3 upstream、91 research、6 validated crypto），不是 100 个有效股票 alpha；新增 accepted alpha 为零。

## 检查与保留失败

最终 36 项季度输入/边界算术/既有 core 检查通过，135 条既有时区 warning 保留。首次 9 失败/26 通过因元数据不是 Registry 所需字面量；修复后 2 失败/34 通过暴露 generic core fixture 未提供新字段，补齐 fixture 后全部通过。原版本与日志保留，全部在真实新快照之前。

首轮输入预处理在 JPM 的大量申报上触发列表成员查找的平方级耗时；核对 PID/命令后仅终止该研究进程，真实子进程退出 −15，保留 28 份快照。第二轮按原来唯一 accession 集合进行等价成员检查，完整重建后逐份核对 28 份旧快照完全相同。没有因性能修改改变财务口径或重新选择结果。

独立输入核验不调用原生季度选择器，逐一重选全部 38,844 个快照，核对已知记录源字段、输入缺失矩阵和真实 Registry 错误。只有输入诊断，没有外置收益引擎。数据参考页还核实作者公开股票信号以 PERMNO/月为键；已有原始下载的日期覆盖不代替股票身份或历史版本认证，本批没有下载大信号面板或改用外部组合收益。

原 34.40%/19.98% 账户基准及所有旧失败保留；年化至少 50%、最大回撤不超过 25% 的目标仍未完成。没有新增财务/行情/分红/公司行动请求，没有订单、部署或运行服务变更。

证据：`source_capture_protocol.json`、`source_receipts.json`、`admission_protocol.json`、`inventory.json`、`research_protocol.json`、`checks_v3.xml`、`implementation_freeze_v2.json`、`input_verification.json`、真实预处理回执、`runtime_v2/prefix_checks.json`、`verification.json` 和 `sdm/strategy_store_snapshot.db`。
