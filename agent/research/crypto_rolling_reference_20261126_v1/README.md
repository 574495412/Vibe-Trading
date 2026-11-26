# 24 小时滚动涨跌幅的基准切换

Fracassi 与 Kogan 在 Coinbase 现货研究中发现，24 小时涨跌幅移出较早一小时的上涨后，接下来一小时的收益倾向于降低。本次按论文方向移植到币安 USDT 永续，取即将移出的一小时对数收益的负值。对照是最近一个已结束小时的反转，以及论文中的 22 小时滞后反转。使用日更 80 币池、每天六个 UTC 决策时点，在信号后五分钟开始计算 1 小时、4 小时价格标签。币安公开接口采用滚动窗口，历史交易者当时看到的榜单未获得。 [论文原稿](https://cesare-fracassi.github.io/files/pdf/Research/Fracassi_Lee_Kogan_2025.pdf.pdf) · [币安 24 小时行情定义](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data#24hr-ticker-price-change-statistics-market_data) · [冻结条件](protocol.json)

| 期段（UTC） | 两个持有期共同观测 | 候选 1 小时 Rank IC | 最近 1 小时反转 Rank IC |
| --- | ---: | ---: | ---: |
| 2024 | 2,192 | −0.00889 | +0.02886 |
| 2025 | 2,189 | −0.00793 | +0.02362 |
| 2026 年至 11 月 9 日 | 1,873 | +0.00182 | +0.04366 |
| 主期合并 | 6,254 | −0.00535 | +0.03146 |
| 11 月 10–25 日独立验证 | 95 | −0.03315 | +0.05770 |

单边 15 bp 时，主期 4 小时多头和空头平均价格标签分别为 −0.322% 和 −0.277%。空头达到 +5% 的比例为 3.26%，最近一小时反转为 4.17%。8 bp 和较晚窗口也未让候选通过冻结门槛。资金账户运行数为零。价格标签使用当时五分钟开盘和双边成本，未计历史资金费及实际成交。 [分期、持有期与成本结果](result.json)

执行 30 次 Vibe-Trading 原生 Registry 和 `factor_analysis`。逐条复算 11,115 个直接行情端点、75,624 个 Rank IC 值和 2,419,776 个含成本价格标签。复算计数包括分期与合并、两侧、两档费用和两个持有期。 [复算证据](verification.json)
