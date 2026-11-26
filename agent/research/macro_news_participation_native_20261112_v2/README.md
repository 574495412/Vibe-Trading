# 宏观事件与新闻：原生研究接入复核

已接入并研究 FOMC 事件、CPI／核心 CPI／失业率状态、公布后的个股反应、新闻覆盖度／文档情绪、FOMC 文本新颖度，以及 VIX 与股票特征的森林交互。它们是本地研究扩展，收益来自项目原生账户，不能称为上游已验证策略。

本次只读复核六个已完成研究目录的实际运行状态、SQLite 初始 bench、原生净值和账户合同。46 次账户尝试中，42 个完整账户有 42 条真实初始 bench；4 个账户因未支持的实际持仓事件中止，完整窗口收益保持未知。本次没有新增账户或重复计算 bench 数量。

统一口径：2023-04-03 至 2026-09-30，固定 2022 年美股 495 股票池，初始 10,000 美元、无杠杆、整数股、现金结算限制，扣佣金及滑点，全部现金分红排除。每种规则报告标准与双倍成本。已观察过的历史不能称独立样本外。

| 研究目录／规则 | 标准扣费日历年化 | 最大回撤 |
|---|---:|---:|
| macro_news_native_20261112_v1 / fomc | 35.21% | 19.94% |
| bls_macro_state_repair_native_20261112_v1 / inflation_cap | 33.64% | 19.87% |
| bls_macro_state_repair_native_20261112_v1 / stagflation_cap | 34.82% | 19.98% |
| bls_macro_state_repair_native_20261112_v1 / stagflation_style | 28.26% | 19.98% |
| bls_macro_state_repair_native_20261112_v1 / lowvol_static | 7.11% | 12.07% |
| macro_response_native_20261112_v1 / macro_response | 29.29% | 22.32% |
| macro_response_native_20261112_v1 / recent_control | 16.63% | 22.02% |
| macro_response_native_20261112_v1 / lagged_control | 29.00% | 21.48% |
| company_news_daily_native_20261112_v1 / coverage | 18.56% | 21.02% |
| company_news_daily_native_20261112_v1 / tone | 18.82% | 11.55% |
| company_news_daily_native_20261112_v1 / mixed | 21.36% | 19.51% |
| fomc_text_response_native_20261112_v1 / text_response | 17.01% | 20.65% |
| fomc_text_response_native_20261112_v1 / unweighted_response | 16.23% | 20.91% |
| fomc_text_response_native_20261112_v1 / blend | 13.56% | 18.74% |
| us_macro_forest_native_20261112_v1 / blend | 21.98% | 32.70% |

基准为 34.40% 年化／19.98% 回撤；FOMC 事件规则为 35.21%／19.94%。所有已完成宏观／新闻候选均未达到 50%／25%，不能据微小改善宣称独立超额收益。4 个未知账户也不能算达标或收益为零。

## 后续数据和试验顺序

1. **公布前一致预期**：已有 112 份缓存原文、168 个初次公布数值，但历史一致预期为 0 条；168 个超预期观察保持未知。需要固定提供者、均值或中位数、指标／期间／单位／变换／季调和公布前快照。原生 `macro_surprises` 接口已能拒绝晚到预期及修订值，尚不能产生有效惊喜因子。
2. **公司相关事件新闻**：当前只承认 42 个抽样源日中的 41 日，名称匹配及全文档语调。优先取得连续历史覆盖、文章时间戳、去重键、历史公司实体映射，并验证具体政策／监管／经营事件与公司的关联。缺源日、未提及、零新闻及无法判断关联必须分开；现有语调不解释为目标公司情绪。
3. **宏观状态分工**：共同宏观变量用于仓位和状态切换；个股对已完成公布窗口的反应用于横截面因子。只有横截面预测才走 Registry／factor_analysis；共同状态不强算横截面 IC。VIX 输入覆盖 877 个执行开盘，但数据完整不代表有收益，森林交互和既有相关失败均保留。
4. **新试验验收**：先冻结单一经济假设、符号、窗口及数据缺失处理；在相同股票池、成本、换仓规则下与无新闻／无宏观对照比较，再通过支持的 SignalEngine→hypothesis/config→原生 backtest→真实 bench 链验证。目标仍为完整窗口扣费日历年化≥50%、最大回撤≤25%；保留失败，不因结果调整参数。

原始出处：[美联储声明与会议日历](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm)、[BLS CPI 原始公布档案](https://www.bls.gov/bls/news-release/cpi.htm)、[BLS 就业公布档案](https://www.bls.gov/bls/news-release/empsit.htm)。公布时钟及处理缓冲是明确的历史重构假设，哈希不能证明历史首次可得。GDELT 日档是 1.0 兼容格式，不能把 2.1 的位置字段能力冒充已有数据。

详细账户路径、未知原因和来源哈希见 [verification.json](verification.json)。本检查未追加分红或公司行动采集，未下单，未改动运行服务。
