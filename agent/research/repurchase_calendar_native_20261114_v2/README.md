# 回购公告三日历日策略 v2：时钟补齐，原生账户仍为 UNKNOWN

本批只应用 274 个经过原始 SEC 文件头核对的来源时钟。250 条正向公告逐值不变，原披露状态、语义审核、入场/退出、分配、费用、股票池及缺失中止规则不变。旧 v1 的两个初始化失败保留，不改写其结果。

补齐后，6,229 个来源记录均可定位，5,951 条不确定更新保留。真实 2026 审核时钟下历史可用正向公告仍为零；source+1h 仅用于明确分开的反事实研究。新闻覆盖、独立经济计划去重及历史首次传播依然未认证。

三个截断/未来扰动探针对新的通知与不确定更新前缀精确一致。共享的 13 个原生拥有模块/测试与父实验哈希相同。原基准两账户及其实际 bench 直接复用，不计新账户。

标准成本、双倍成本各实际执行一次 hypothesis/configuration/SignalEngine/backtest 链。两次均在 `2024-10-03` 以 `UNKNOWN_REPURCHASE_SOURCE_DURING_HOLD:CZR.US` 中止：持仓期间遇到来源 `0001590895__0001193125-24-231231`，正文已经取得但尚未完成相关语义审核。不得将“未审核”当作无新闻。

| 本批账户 | 原生子进程 | 完整窗口收益 | 实际 bench |
|---|---:|---|---:|
| source_standard | 退出 1 | UNKNOWN | 0 |
| source_stress | 退出 1 | UNKNOWN | 0 |

编排脚本退出 0 只表示两个尝试均到达终态，不表示账户成功。失败运行没有生成财务 artifact，两条策略副本均已禁用。SQLite 原数据库经完整性检查，并保存稳定快照 `runtime/strategy_store_snapshot.db`，其中 bench_history 为零。没有截短窗口或计算中止前 CAGR。

账户仍为 USD 10,000、2023-04-03 至 2026-09-30、原固定股票池、无杠杆/整数股/原生结算、不计全部现金分红，佣金 0.003/最低 1、滑点 0.001，压力场景费用及滑点双倍。与原 v1 的配置只差 artifact ID，输入桥逐字节相同，SignalEngine 只更换 context 路径。

原基准扣费日历年化 34.40%、最大回撤 19.98% 仍是保留基准，未达到 50%/25% 目标。本批新 Registry、factor_analysis、成功账户、bench 均为零，没有行情/分红/公司行动采集、订单或服务变更。

`potential_source_review_frontier.json` 另冻结全部 250 条通知的潜在三日历日区间中，与同发行人相交的十份不确定来源。队列不使用实际持仓、价格、资金或收益进行选择，含九份已取得正文和一份未知来源；它只用于下一步数据审核，不是语义标签、参数修改、收益验证或完整新闻覆盖。

主要证据：`protocol.json`、`clock_application_audit.json`、`implementation_freeze_v2.json`、`prefix_checks.json`、`runtime/accounts.json`、各运行回执、SQLite 快照及 `verification.json`。来源时钟的原字节与核对过程在独立封存的 `sec_acceptance_clock_cohort_20261114_v1`。
