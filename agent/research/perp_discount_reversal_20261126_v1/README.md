# 永续折价能否筛出急跌后的大反弹

在 2026 年 1 月 1 日至 11 月 9 日 05:00 UTC 的日更前 80 币池内，检验急跌与成交价相对标记价折价的交互。交易价和标记价采用已结束的同一根五分钟 K 线收盘值，只用更早的 42 个四小时时点估计尺度。对照包括单看四小时标准化跌幅、单看折价。 [冻结假设](protocol.json) · [币安原始字段](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data)

| 因子 | 主检验 24 小时 Rank IC | 4 小时 Rank IC | 72 小时 Rank IC |
|---|---:|---:|---:|
| 单看跌幅 | 0.01461 | 0.02601 | 0.01406 |
| 单看折价 | -0.00544 | -0.00464 | 0.00001 |
| 跌幅 × 折价 | 0.00720 | 0.01427 | 0.00393 |

在同样的 245 个日期，每次各取前八币，以每边 15 基点折算价格标签。加入折价后，24 小时达到 +5% 的比例从 11.12% 降到 10.87%，跌至 −5% 的比例从 15.51% 降到 13.98%，中位数从 −0.87% 升到 −0.73%。这组样本的左尾较轻，大幅上涨命中率和整体排名能力均未改善，候选未通过预设准入。 [完整原生诊断与准入结果](result.json)

Vibe-Trading 0.1.18 的隔离 Registry 及 `factor_analysis` 共完成 15 次调用。3,315 个独立标量重算的最大误差为 1.34×10⁻¹³，两个截断点通过时序因果检查。前瞻标签从信号确认五分钟后开始，未计真实资金费或盘口成交。无新增资金账户或 bench。

可操作规则由本地定义。从 Glassnode 的公开卖出压力分析和 Bianchi 等人的流动性供给论文得到机制线索。Binance 和 OKX 带单员公开历史用于观察持仓行为及收益来源，其中 OKX 公共已平仓接口仅提供最近三个月。排名、已平仓样本和文章结论均不能提供固定因子的历史账户收益。 [Glassnode 公开视频简介](https://www.youtube.com/watch?v=_gcp4sqeAKM) · [作者论文](https://eprints.lancs.ac.uk/id/eprint/172093/) · [Binance 带单员指标](https://www.binance.com/en-IN/support/faq/detail/607c124c574a417bbf734f9035ee9d28) · [OKX 带单历史接口](https://www.okx.com/docs-v5/en/#copy-trading-rest-api-get-lead-trader-lead-position-history)
