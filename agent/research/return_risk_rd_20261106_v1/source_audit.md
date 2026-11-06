# GitHub 来源审计与采用决定

2026-11-06（Asia/Shanghai）。这是固定版本、有限范围的源码采用审计，不是全 GitHub 收益排名。先复用本机已有原版运行和失败记录，再读取七个官方仓库；未以 stars、注册因子数或 README 的 production 字样证明盈利。

本阶段首选 **QuantConnect LEAN 的 SPY EMA15/30 官方示例规则**作简单趋势基线，原因是规则、指标初始化和测试源码可核验，现有 SPY 数据与研究账户接口可以承接，且不需要重新取得股票财报或扩展历史池。它是成熟引擎中的教学示例，**不是经过证实的盈利策略**。本轮是原规则决策核对与本地日频含成本适配；不称完整 LEAN 引擎、原示例分钟调度或作者收益的逐笔复刻。若经济结果不佳，保留失败，不调整均线周期或阈值挽救。

## 1. 已有证据复用

| 本机来源 | 已有证据与当前用途 | 不能推出的结论 |
|---|---|---|
| [TradingAgents FinRL 采用记录](/Users/chrise/GitHub/TradingAgents/docs/research/equities_github_reference_20261027/adoption.md) | 完整原版 AdaptiveRotation v1.2.2、31 个必需价格序列、2026-10-23 原生权重与审计已运行；此次 HEAD 仍为同一 commit。直接复用，不重新声称首次接通。 | 单次权重不是完整收益；Yahoo 适配并非作者 FMP 快照。 |
| [TradingAgents 来源目录](/Users/chrise/GitHub/TradingAgents/docs/research/equities_github_reference_20261027/catalog.json) | 已审计十个来源；多项高收益标题来自杠杆、缺许可证、当前成分池、资金流混入或无法对齐。 | 不按各自标题年化混排；无许可证代码不进入本次复制采用。 |
| [CZ 美股接入说明](/Users/chrise/GitHub/CZ-Agent/docs/equities-native-readiness.md) | 来源/配置哈希、卖出优先、范围外持仓保护、稳定订单身份、历史订单预览已有设计。 | 该文是 2026-10-27 的历史状态；不能覆盖 Vibe-Trading 后来的长桥模拟接通事实，也不能证明每日持仓风控已运行。 |
| [NFI 原版复现](/Users/chrise/GitHub/TradingAgents/docs/research/regime_program/nfi_original_reproduction_20261027/README.md) | X8 v18.0.146、2025-01 原配置 3x/5bps，72 笔交易、217 笔成交逐笔匹配；净收益 81.89% 只属于这个月。风险/费用对照和未触发止损均保留。 | 不把单月年化，不向美股 ETF 转移结论；已平仓回撤和全持仓回撤不能混用。 |
| [CZ 现货后续研究](/Users/chrise/GitHub/CZ-Agent/docs/crypto-spot-baseline-20261105/README.md)、[Freqtrade 研发路线](/Users/chrise/GitHub/freqtrade/docs/crypto-rd-roadmap-20261105.md) | 后续已有现货长期回测、极端行情成交疑点及官方 lookahead 出场时间告警；引用最新失败边界，不只引用早期成功月份。 | 告警未定位，不可宣传通过未来函数验证；加密收益不纳入美股横排。 |
| [NFI 本机 derisk 文档](/Users/chrise/GitHub/NostalgiaForInfinity/docs/position-management/derisking-system.md) | 已读模式相关减仓说明；文中泛化的止盈叙述与具体负收益阈值不是同一语义。 | 文档描述不能替代实际条件分支、成交和持仓净值；不复制其阈值作为 ETF 风控。 |
| [既有策略总审计](/Users/chrise/GitHub/TradingAgents/docs/research/regime_program/existing_strategy_review_20261028/README.md) | 归并重复账户、独立现金复核、保持不同市场/原币/窗口分组的做法直接沿用。 | 场景数不等于独立策略数，多个回测不等于多个独立样本。 |

## 2. 固定源码、许可证与采用表

所有 commit 在本次联网时锁定；完整值和逐文件 SHA-256 见 [source_manifest.json](source_manifest.json)。只下载官方 raw 源码文件到 Git 外私有 cache，不安装或运行上游券商入口。以下“存在测试”表示已经取得/核查测试源码，不表示本轮运行了上游完整测试套件。

| 来源与固定 commit | 许可证 | 模块、数据与工程证据 | 本阶段采用决定 |
|---|---|---|---|
| [QuantConnect/Lean](https://github.com/QuantConnect/Lean/tree/d1c09284c438b70eb965b7dc40f44e7dca69e7b5) `d1c09284c438b70eb965b7dc40f44e7dca69e7b5` | [Apache-2.0](https://github.com/QuantConnect/Lean/blob/d1c09284c438b70eb965b7dc40f44e7dca69e7b5/LICENSE) | `Algorithm.Python/MovingAverageCrossAlgorithm.py`；`Indicators/ExponentialMovingAverage.cs` 及对应测试；三种 `Algorithm.Framework/Risk` 模块及相应测试。原例 SPY 分钟订阅、日指标；执行引擎及券商支持属于框架能力。 | **采用原信号与 EMA 语义进行首项复现**；风控接口及测试作参考。没有安装完整 LEAN runtime，不宣称其执行能力已移植。 |
| [microsoft/qlib](https://github.com/microsoft/qlib/tree/54355232463878d2eebb91fe0ee5fa7fa1f5976c) `54355232463878d2eebb91fe0ee5fa7fa1f5976c` | [MIT](https://github.com/microsoft/qlib/blob/54355232463878d2eebb91fe0ee5fa7fa1f5976c/LICENSE) | `qlib/contrib/data/loader.py`、`qlib/contrib/evaluate.py`；数据/特征/训练/回测组件。需要自己的时点数据、市场日历与标签；不自带合格美股 PIT 财务历史。此次未核实完整测试范围。 | **复用既有因子定义审计，暂不新增模型依赖**。502 个登记因子没有形成 502 份超额证据；先保留简单、可解释、低重复特征。 |
| [FinRL-Trading](https://github.com/AI4Finance-Foundation/FinRL-Trading/tree/4409abe925c904e570be78ebfb5e77ac3491dff8) `4409abe925c904e570be78ebfb5e77ac3491dff8` | [Apache-2.0](https://github.com/AI4Finance-Foundation/FinRL-Trading/blob/4409abe925c904e570be78ebfb5e77ac3491dff8/LICENSE) | `adaptive_rotation_engine.py`、`risk_manager.py`、`walk_forward.py`、`run_adaptive_rotation_strategy.py`、v1.2.2 YAML；多资产周度排名/日监控；31 个必需日 OHLCV（含基准/风险序列）。已有本机原生信号证据。 | **保留第二优先级原生全期复现**，先记录下述两个已确认源码差异；不默默修原版。不把运行单日权重再交付一次充当新研究。 |
| [Riskfolio-Lib](https://github.com/dcajasn/Riskfolio-Lib/tree/344b899eb72e5636330647f08e3c5d88a8f71a84) `344b899eb72e5636330647f08e3c5d88a8f71a84` | [BSD-3-Clause](https://github.com/dcajasn/Riskfolio-Lib/blob/344b899eb72e5636330647f08e3c5d88a8f71a84/LICENSE.txt) | `riskfolio/src/Portfolio.py`、`RiskFunctions.py`；协方差、风险预算、CVaR/CDaR 等优化。输入为时序一致的收益矩阵和约束，依赖求解器；此次未执行或认证优化测试。 | **参考风险定义，暂不安装/导入求解器**。先量化固定组合与简单波动缩放；优化可行解不等于可成交账户或超额。 |
| [skfolio](https://github.com/skfolio/skfolio/tree/0db206ed812622088cbd33af2e34a0f4762fa71e) `0db206ed812622088cbd33af2e34a0f4762fa71e` | [BSD-3-Clause](https://github.com/skfolio/skfolio/blob/0db206ed812622088cbd33af2e34a0f4762fa71e/LICENSE) | `model_selection/_walk_forward.py`、`optimization/convex/_risk_budgeting.py`，相应 `test_walk_forward.py`、`test_risk_budgeting.py` 已取得。需要历史收益矩阵；线性交易成本项不覆盖整数股/最低费用/结算。 | **未来验证划分、风险预算候选**；本轮未导入。已看历史不能借 WalkForward 类重命名独立样本外。 |
| [Freqtrade](https://github.com/freqtrade/freqtrade/tree/0789f5d5c3e7649e2b83f82d65ecb2e1381f02ad) `0789f5d5c3e7649e2b83f82d65ecb2e1381f02ad` | [GPLv3](https://github.com/freqtrade/freqtrade/blob/0789f5d5c3e7649e2b83f82d65ecb2e1381f02ad/LICENSE) | `plugins/protections/max_drawdown_protection.py`、`optimize/analysis/lookahead.py`、`tests/plugins/test_protections.py`；加密交易所 OHLCV、订单、资金费/市场规则。 | **仅借鉴交易生命周期、保护锁与检查思路**；没有复制 GPL 代码进本轮实现，没有作为美股券商层替代品。 |
| [NostalgiaForInfinity](https://github.com/iterativv/NostalgiaForInfinity/tree/817aeb787a894f22b9d005fcdafd3c17d46d4879) `817aeb787a894f22b9d005fcdafd3c17d46d4879` | [GPLv3](https://github.com/iterativv/NostalgiaForInfinity/blob/817aeb787a894f22b9d005fcdafd3c17d46d4879/LICENSE) | 当前 `NostalgiaForInfinityX8.py` 与 README 已下载；原版复现仍固定旧 `1af55971d3a64703ec449078e09fdec257d0d3c6`，不把当前源码替换旧报告版本。依赖 Freqtrade、加密多周期与原配置。 | **分市场参考，ETF 不采用其交易规则**。DCA、grinding、部分退出必须按完整持仓计收益；当前 HEAD 不因旧版本成功而自动验证。 |

## 3. 首项基线的精确定义与适配界限

[原算法](https://github.com/QuantConnect/Lean/blob/d1c09284c438b70eb965b7dc40f44e7dca69e7b5/Algorithm.Python/MovingAverageCrossAlgorithm.py) 为 SPY EMA15/EMA30：slow ready 后每日最多决策一次；空仓时 `fast > slow * (1 + 0.00015)` 买至 100%；持仓时 `fast < slow` 清仓。容忍带只用于入场。没有重新寻找最优周期、止损或容忍值。

[EMA 源码](https://github.com/QuantConnect/Lean/blob/d1c09284c438b70eb965b7dc40f44e7dca69e7b5/Indicators/ExponentialMovingAverage.cs) 的平滑系数为 `2/(N+1)`；前 N−1 点未 ready，第 N 点使用前 N 点 SMA 为初值，后续递推。不能用默认首点初始化的 `pandas.ewm` 冒充完全相同的指标。对应[上游测试](https://github.com/QuantConnect/Lean/blob/d1c09284c438b70eb965b7dc40f44e7dca69e7b5/Tests/Indicators/ExponentialMovingAverageTests.cs)已保存，运行环境与本地测试结果由实验单独记录。

原示例 2009-01-01 至 2015-01-01、100,000 美元、默认分钟订阅及日指标。此次沿用项目可核验历史、日收盘可见信号、下一交易日开盘、10,000 美元整数股、明确费用/股息/结算规则。此外，原版 `Common/AlgorithmSettings.cs` 默认保留 0.25% 自由资金并设置 0.1% 最小订单保证金占比，`SetHoldings(..., 1.0)` 只是名义满仓目标。本地整数股与费用现金约束不冒称相同委托数量。更换时间、资金、数据来源、价格调整及执行时刻均是适配差异；其收益不是原作者 2009–2015 业绩。最初热身、支付日分红现金、结算等待、未成交订单和期末估值以冻结实验协议为准。

该示例源码没有提供可核对的盈利承诺。本轮不声称复现某个作者收益标题；分别报告“规则/指标一致性”“本地适配账户收益”“执行验证状态”。这使负结果也能完成首阶段研究交付。

## 4. 风控模块的真实语义

| 上游机制 | 核验的实际行为 | 本工程应保留的边界 |
|---|---|---|
| [LEAN MaximumDrawdownPercentPortfolio](https://github.com/QuantConnect/Lean/blob/d1c09284c438b70eb965b7dc40f44e7dca69e7b5/Algorithm.Framework/Risk/MaximumDrawdownPercentPortfolio.py) | 默认相对初始值；`is_trailing=True` 才相对峰值；严格低于负阈值且 targets 非空时生成零目标；触发后重置 initialized。 | 不是跨重启持久熔断，也不保证跳空后损失止于阈值；不能直接把用户历史 35% 筛选约束变成它的默认 5% 止损。 |
| [LEAN PerSecurity](https://github.com/QuantConnect/Lean/blob/d1c09284c438b70eb965b7dc40f44e7dca69e7b5/Algorithm.Framework/Risk/MaximumDrawdownPercentPerSecurity.py) | 使用持仓未实现收益率；不是单标的从历史高点的价格回撤。 | 单名成本止损和组合峰值回撤要分别记录；不能都命名 maximum drawdown 后混用。 |
| [LEAN TrailingStop](https://github.com/QuantConnect/Lean/blob/d1c09284c438b70eb965b7dc40f44e7dca69e7b5/Algorithm.Framework/Risk/TrailingStopRiskManagementModel.py) | 记录内存中的绝对持仓价值状态；空仓或方向改变会清除/重置，触发产生零目标并取消 insights。 | 目标不是已成交；仓位数量变化、执行延迟和重启持久性仍需本地验证。 |
| [Freqtrade MaxDrawdown](https://github.com/freqtrade/freqtrade/blob/0789f5d5c3e7649e2b83f82d65ecb2e1381f02ad/freqtrade/plugins/protections/max_drawdown_protection.py) | 从 `is_open=False` 的成交持仓记录计算；equity 模式也只累计已平仓绝对利润；返回保护锁而非清仓回执。 | 不能作为包含浮亏的账户权益风控，更不能验证美股现金结算与跨币种借款。 |
| [skfolio RiskBudgeting](https://github.com/skfolio/skfolio/blob/0db206ed812622088cbd33af2e34a0f4762fa71e/src/skfolio/optimization/convex/_risk_budgeting.py) | 在估计收益/协方差和约束上优化风险贡献；成本作为权重变化的线性项。 | 风险预算是估计值；与最小佣金、整数股、部分成交后的真实风险仍需二次核算。 |

这些模块说明成熟实现可以减少工程重复，但默认行为仍需审计。首阶段不把任何新保护覆盖在已运行 QUAL/MTUM 发布上；后续消融在独立离线账户中计算收益损失、回撤改善、换手和错失反弹，再决定是否单独模拟。

## 5. FinRL 的两个保留问题

本次直接下载的同一固定 commit 再次确认：

1. [`adaptive_rotation_engine.py`](https://github.com/AI4Finance-Foundation/FinRL-Trading/blob/4409abe925c904e570be78ebfb5e77ac3491dff8/src/strategies/adaptive_rotation/adaptive_rotation_engine.py) `_init_modules` 将 `config.ranking.top_n_per_group` 传入 `lookback_weeks`。不能只按配置名称叙述实际回看长度。
2. [`run_adaptive_rotation_strategy.py`](https://github.com/AI4Finance-Foundation/FinRL-Trading/blob/4409abe925c904e570be78ebfb5e77ac3491dff8/src/strategies/run_adaptive_rotation_strategy.py) 的 fast-track 分支只记录拟减少敞口并更新峰值，没有追加实际权重变更结果。日志计数不证明减仓发生。

README 的 Adaptive Rotation 年化 22.32%、最大回撤 21.46% 为作者 2018-01 至 2025-10 历史声明；另一个混合方案 2025-10 至 2026-03 的 19.76% 累计/62.16% 年化是作者纸面账户声明。它们尚未在本项目同输入、同成本、同整数股账本完整复现，更不是实盘证据。[作者说明](https://github.com/AI4Finance-Foundation/FinRL-Trading/blob/4409abe925c904e570be78ebfb5e77ac3491dff8/README.md)。

后续若继续这条主线，应先原样运行全期并保存上述分支的事件轨迹，随后另立最小修复版与原版并排；不得一边修默认行为一边声称原版收益已精确复现。

## 6. 取证与复核

私有源码 cache：`/Users/chrise/.cache/vibetrading/rd_sources_20261106_v1/`。无密钥、账户回执或私人订单写入本表。清单保存每次成功文件的固定 URL、大小、SHA-256，以及五个 404 路径；404 后使用已经观察到的真实路径更正，没有伪造内容。GitHub API metadata 批量读取遇到 403 限流，改用 `git ls-remote ... HEAD` 与固定 commit raw 下载，未因此推测许可证或分支版本。

可重取的只读命令模式（以首基线为例）：

```sh
git ls-remote https://github.com/QuantConnect/Lean.git HEAD
curl --fail --location 'https://raw.githubusercontent.com/QuantConnect/Lean/d1c09284c438b70eb965b7dc40f44e7dca69e7b5/Algorithm.Python/MovingAverageCrossAlgorithm.py' -o /tmp/lean-moving-average-original.py
shasum -a 256 /tmp/lean-moving-average-original.py
```

`ls-remote` 只用于记录检查时的 HEAD；重现必须使用清单中的固定 commit，不能用以后变化的 HEAD 覆盖来源。本次 42 个成功源码/许可/测试文件已逐个哈希；未运行下载的上游脚本或安装其部署依赖。许可文本保存于私有 cache；后续复制或分发任何上游实现时须随实际采用文件保留版权及许可，不能将本表当作许可文件替代品。
