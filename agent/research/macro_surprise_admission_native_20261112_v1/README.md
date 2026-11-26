# 宏观公布值与历史一致预期：原生输入校验

新增 `backtest.loaders.macro_surprises.admit_macro_surprises`，用于后续宏观
“公布值减市场预期”研究。这是本地原生输入扩展，当前没有补出历史一致预期，
也没有新增收益、因子或回测结果。

接口要求固定预期提供者与均值／中位数，匹配同一次公布、指标、统计期间、
单位、同比／环比／水平值及季调口径。只使用初次公布值，并选择公布前已经
可见的最后一份预期快照。公布时或公布后才可见的预期，即使落在实际值的一小时
处理缓冲内，也不能参与。新快照口径错误或缺值时保持未知，不回退挑旧值。
事后修订不能改写初次公布的差值，原始差值也不自动代表股票多空方向。

本次复核 112 份已缓存公布原文及 168 个数值，涵盖 56 个月的整体 CPI 同比、
核心 CPI 同比和失业率。重放与项目**已完成修复并重新原生回测**的 BLS 输入
逐行一致。没有历史一致预期快照，因此 168 个超预期观察全部为未知，零个被
填成 0、前值或未来预测。历史前缀及未来值扰动检查通过；未下载新的分红或
公司行动资料。详见 [results.json](results.json)。

首次核对误选了已被拒绝的 BLS 前身输入：其 2023 年 5 月失业率把变动
0.3 个百分点误读成水平 0.3%，原文及修复值为 3.7%。本次校验在生成输出前
拒绝该输入，随后转用既有修复版本。原错误数据、旧账户、拒绝记录和本次
失败协议均保留；没有修改策略或重调参数。详见 [input_rejection.json](input_rejection.json)。

可考虑的公共预期来源包括费城联储
[SPF](https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/survey-of-professional-forecasters)，
其为季度调查，提供均值、中位数和历史公布资料。它不能直接替代每次月度
CPI／就业公布前的市场一致预期；必须先核实期间、变换及公布时钟。
[BLS CPI 说明](https://www.bls.gov/cpi/questions-and-answers.htm)用于核对指标口径。
本次没有导入或重新标记任何 SPF 预测值。

此前宏观／新闻研究的真实账户结果保持不变：同口径原组合扣费日历年化
34.40%、回撤 19.98%；FOMC 规则 35.21%／19.94%，新闻覆盖度与文档情绪
组合 21.36%／19.51%，均未达到 50%／25%。见
[既有完整账户汇总](../macro_news_research_summary_20261112_v1/summary.json)。
本次数据接口测试不能增加该汇总的账户或 bench 数量。

当前原文是后来取得的历史档案，时钟及哈希校验不等于历史首次可得认证。
后续仍需获取有来源与公布前时钟的预期快照、冻结经济假设，再走支持的
SignalEngine／原生账户／实际 SQLite bench。若提出股票横截面因子，还须
Registry／factor_analysis；共同宏观状态不强行计算横截面 IC。
目标继续保留为扣费日历年化至少 50%、最大回撤不超过 25%，尚未完成。

复核命令（完成目录禁止覆盖，重建应另冻新目录）：

```sh
PYTHONPATH=agent .venv/bin/python agent/research/macro_surprise_admission_native_20261112_v1/audit_inputs.py
.venv/bin/python -m pytest -q agent/tests/test_macro_surprises.py agent/tests/test_historical_events.py agent/tests/test_bls_releases.py
```
