# 宏观与新闻：VIX 原生输入补充

宏观事件与新闻已参加策略研究；本次新增 Cboe VIX 的原生输入模块。
这是本地扩展，不是上游官方盈利策略，也尚未形成新的 VIX 回测收益。

已核对先前四组研究的 30 个真实原生账户及 30 条 initial bench：

| 组合 | 扣费日历年化 | 最大回撤 |
|---|---:|---:|
| 原始多因子基准 | 34.40% | 19.98% |
| FOMC 事件规则 | 35.21% | 19.94% |
| 通胀／就业滞胀仓位规则 | 34.82% | 19.98% |
| 宏观公布后股价反应组合 | 29.29% | 22.32% |
| 新闻覆盖度与文档情绪组合 | 21.36% | 19.51% |

这些是同一 US495 固定股票池、USD10000、2023-04-03 至 2026-09-30、
无杠杆且排除全部现金分红的账户比较。标准／压力成本均已有实际回测。
全部新规则未达到年化至少 50%、回撤不超过 25% 的目标；FOMC 的小幅
历史改善不构成独立样本外验证。完整策略、成本及账户链接见
[既有研究汇总](../macro_news_research_summary_20261112_v1/summary.json)。

本次通过 `backtest.loaders.cboe_vix` 验证原始 CSV 哈希，生成 OHLC、
上一 XNYS 收盘值及一交易日变动。2020-01-02 至 2026-09-30 共 1695 个
美股交易日完整可用，原账户窗口的 877 次开盘均能对齐前一交易日数据。
33 条非 XNYS 日期没有制造美股交易；全源 47 条异常 OHLC 都在本次区间外，
仍保留在审计中。数据和逐项检查见 [results.json](results.json)。

Cboe 方法文档列出 VIX 常规公布时段至纽约时间 16:15，因此本地研究将
每日数据保守建模为 17:15 可用，最早下一美股交易日开盘使用。夏令时、
节假日和缺失数据按实际 XNYS 日历处理；缺失前一天不回退到更旧的 VIX。
这是一小时处理缓冲的假设，不能证明历史 CSV 当时已发布或未被修订。
VIX 只是宏观特征，不是可交易股票或 VIX 期货收益。

来源：[Cboe 历史数据](https://www.cboe.com/tradable-products/vix/vix-historical-data)，
[Cboe VIX 方法文档](https://cdn.cboe.com/resources/indices/Volatility_Index_Methodology_Cboe_Volatility_Index.pdf)。
原始源字节和收据沿用已捕获目录；[evidence_manifest.json](evidence_manifest.json)
记录确切哈希，没有重新下载或执行第三方代码。

本次 17 项 VIX 测试通过；同轮已有宏观／新闻测试 68 项通过。独立 CSV／
zoneinfo 核对 13676 个数值、2572 个时钟，历史前缀和未来扰动检查通过。
此阶段新增 0 个因子、0 次 factor_analysis、0 个账户和 0 条 bench。
VIX 策略仍需先冻结规则和对照，再走 Registry／factor_analysis（若提出
新因子）及 SignalEngine／原生回测／实际 bench 链。

尚待研究的数据包括历史市场一致预期、准确的新闻主体与事件语义、
可证明当时可得的模型和语料。现有 CPI／就业实际值不是“超预期”，
名字匹配下的整篇文档情绪也不是经过验证的公司事件情绪。
现有新闻研究只采样 42 个决策对应源日，41 日成功；不得称为全窗口
逐日新闻覆盖。旧失败、缺失源日与样本外不足均保留。

复现输入：在仓库根目录使用
`PYTHONPATH=agent .venv/bin/python agent/research/macro_vix_inputs_native_20261112_v1/prepare_inputs.py`。
已完成目录禁止覆盖 `results.json`；复核应读取现有工件和清单，或在新版本
目录冻结相同协议后重建。没有提交订单、部署或修改运行服务。
