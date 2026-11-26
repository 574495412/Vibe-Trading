# 宏观事件与新闻：原生研究结果汇总

宏观事件、新闻风险和公司文本已接入本地原生研究扩展。此次只读核对11个研究目录的78次真实账户尝试：74个完整账户、74条实际SQLite初始bench，另4个完整窗口结果UNKNOWN。包含重复基准、风险暴露和缺失掩码对照，不等于74个独立策略。此次新增账户与bench均为0。

同口径：2023-04-03至2026-09-30、固定2022美国495股、初始USD10,000、无杠杆、整数股、原生现金结算、全部现金分红排除、原标准与双倍成本。下表为实际日历年化，区别于原生bench的252交易日年化。

| 冻结规则 | 标准成本年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |
|---|---:|---:|---:|---:|
| 原基准 | 34.40% | 19.98% | 32.88% | 20.33% |
| FOMC事件规则 | 35.21% | 19.94% | 33.38% | 20.32% |
| 通胀仓位上限 | 33.64% | 19.87% | 32.14% | 20.28% |
| 滞胀仓位上限 | 34.82% | 19.98% | 33.28% | 20.33% |
| 公布后个股反应 | 29.29% | 22.32% | 28.48% | 22.94% |
| 新闻覆盖度与文档语调 | 21.36% | 19.51% | 18.95% | 18.98% |
| FOMC文本及个股反应 | 17.01% | 20.65% | 15.71% | 21.49% |
| VIX与股票特征森林 | 21.98% | 32.70% | 20.15% | 33.09% |
| EPU新闻不确定性状态 | 29.18% | 16.26% | 29.03% | 16.47% |
| 通胀模型预测误差切换 | 30.96% | 19.61% | 29.03% | 19.65% |
| GPR地缘新闻风险状态 | 25.37% | 13.18% | 22.28% | 13.52% |
| 公司公告FinBERT语调 | 9.79% | 20.53% | 8.34% | 20.60% |
| 公司公告语调变化 | 13.19% | 20.59% | 11.58% | 20.85% |

全部已完成账户均未达到年化50%、回撤不超过25%。FOMC事件规则相较基准小幅改善，尚不能证明独立超额收益；EPU/GPR降仓降低回撤但损失收益，必须同时看各原报告的固定预算对照。已观察过的股票池与窗口不是独立样本外。保留冻结失败，不按结果更改符号、窗口、权重或成本。

## 尚缺的数据与研究边界

- 真正的公布前一致预期仍为0条，已有168个初次公布数值不等于168个有效预期差。Cleveland历史模型预测是模型输出，不能冒充市场一致预期。下一步须先取得具名提供者、公布前快照及统一单位，才可研究超预期。
- 日度名称匹配新闻仅41/42个抽样源日，不是连续全市场历史。文档语调不等于目标公司情绪；下一步先验证发布时间、去重、历史实体关联、政策或监管事件与公司的关系，再冻结新假设。
- 共同宏观状态用于仓位与状态切换，不能强算横截面IC。个股反应与文本走Registry/factor_analysis，再经支持的SignalEngine和实际原生账户。注册本身不算回测。
- 历史文件版本与当前哈希不认证历史首次可得时钟。原有未知持仓事件保持UNKNOWN，不把中止结果算零收益或缩短窗口报收益。本次没有新分红或公司行动采集。

来源：[美联储声明及会议日历](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm)、[BLS初次公布档案](https://www.bls.gov/bls/news-release/cpi.htm)、[GPR作者历史新闻风险资料](https://www.matteoiacoviello.com/gpr.htm)。来源方法不是本地交易规则的收益认证。

## 实际运行证据

[逐账户状态、原生净值重算和实际SQLite bench](verification.json)保存本次读回内容及来源文件哈希。各原始研究保留假设/config/SignalEngine/实际backtest/link/bench链和隔离克隆禁用记录；未知与失败记录均未改写。

- [macro_news_native_20261112_v1](../macro_news_native_20261112_v1/results.json)
- [bls_macro_state_repair_native_20261112_v1](../bls_macro_state_repair_native_20261112_v1/results.json)
- [macro_response_native_20261112_v1](../macro_response_native_20261112_v1/results.json)
- [company_news_daily_native_20261112_v1](../company_news_daily_native_20261112_v1/results.json)
- [fomc_text_response_native_20261112_v1](../fomc_text_response_native_20261112_v1/results.json)
- [us_macro_forest_native_20261112_v1](../us_macro_forest_native_20261112_v1/results.json)
- [us_epu_vintage_native_20261112_v1](../us_epu_vintage_native_20261112_v1/results.json)
- [us_nowcast_error_native_20261112_v1](../us_nowcast_error_native_20261112_v1/results.json)
- [us_gpr_vintage_native_20261113_v1](../us_gpr_vintage_native_20261113_v1/results.json)
- [company_finbert_text_native_20261112_v1](../company_finbert_text_native_20261112_v1/results.json)
- [earnings_tone_change_native_20261113_v1](../earnings_tone_change_native_20261113_v1/results.json)
