# 多来源量化研发：本轮没有新因子通过准入

来源已扩展到论文、GitHub、YouTube 量化博主与作者博客。筛查 9 篇论文线索和 4 组作者/博主来源，冻结 HQM、Clenow90、下行 Beta 三项候选后才计算新收益。采用 Vibe-Trading 原生流程；“官方”指项目工作流，不代表作者或平台为收益背书。

三项候选均未过冻结因子门槛。Clenow90 与纯斜率对照秩相关 0.990301，在查看收益前已标记重复，只保留增量诊断。没有翻转方向、调参、替换候选或删股救活。

## 因子检验

45 个月末，以后一月调整价收益作标签。HQM/Clenow 在共同发行人池；下行 Beta 及其对照在共同池剔除波动率最高 20% 后检验。要求 IC > 0.03、IR > 0.5、正 IC 比例 > 55%。

| 因子/匹配对照 | IC | IR | 正 IC 比例 |
|---|---:|---:|---:|
| HQM | 0.0311 | 0.1706 | 62.22% |
| CLENOW90 | -0.0126 | -0.0727 | 53.33% |
| DBETA80 | 0.0724 | 0.2706 | 62.22% |
| M12_PRICE | 0.0438 | 0.2129 | 62.22% |
| SLOPE90 | -0.0171 | -0.0980 | 51.11% |
| BETA80 | 0.0716 | 0.2461 | 60.00% |

## 同契约账户结果

USD 10,000；2023-01-03 至 2026-09-30；月度目标、次日开盘、整股买入、无杠杆、结算现金和末日扣费平仓。公司行动交付及零股处置沿用冻结模型，不是已核实券商成交。标准成本：佣金 30 bp / 最低 $1、滑点 10 bp；压力：60 bp / $2 / 20 bp。下表为未知到账款毛额估值情景，未知到账款不可支用；另有零估值情景，全部结果在 JSON。CAGR 按日历时间计算，与原生 252-bar annual_return 分列。

| 账户 | 标准 CAGR | 压力 CAGR | 标准最大回撤 | 标准相对 SPY |
|---|---:|---:|---:|---:|
| HQM | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN |
| CLENOW90 | 6.50% | 1.45% | 14.87% | -14.44 pp |
| DBETA80 | 17.87% | 14.01% | 18.01% | -3.07 pp |
| M12_PRICE | 20.48% | 16.85% | 20.95% | -0.46 pp |
| SLOPE90 | 7.53% | 3.05% | 17.99% | -13.41 pp |
| BETA80 | 9.56% | 6.82% | 17.76% | -11.37 pp |
| COMMON_EQ | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN |
| SPY | 20.94% | 20.50% | 18.40% | +0.00 pp |
| MTUM | 23.88% | 23.50% | 20.74% | +2.95 pp |

未完成账户的原因保留如下，不用零收益代替：

- HQM: ValueError: UNRESOLVED_MATERIAL_ACTION:HOLX.US:2026-04-07:CASH_AND_CONTINGENT_RIGHT
- COMMON_EQ: ValueError: UNRESOLVED_MATERIAL_ACTION:PARA.US:2025-08-07:CLASS_B_ELECTION_MERGER

| 候选 | 成本 | 未知款估值 | 相对匹配对照 CAGR 增量 | 账户门槛 |
|---|---|---|---:|---|
| HQM | standard | gross | UNKNOWN | UNKNOWN |
| HQM | standard | zero | UNKNOWN | UNKNOWN |
| HQM | stress | gross | UNKNOWN | UNKNOWN |
| HQM | stress | zero | UNKNOWN | UNKNOWN |
| CLENOW90 | standard | gross | -1.03 pp | FAIL |
| CLENOW90 | standard | zero | -1.03 pp | FAIL |
| CLENOW90 | stress | gross | -1.60 pp | FAIL |
| CLENOW90 | stress | zero | -1.60 pp | FAIL |
| DBETA80 | standard | gross | +8.31 pp | FAIL |
| DBETA80 | standard | zero | +8.31 pp | FAIL |
| DBETA80 | stress | gross | +7.19 pp | FAIL |
| DBETA80 | stress | zero | +7.19 pp | FAIL |

## 验收与边界

36 个冻结场景全部尝试：28 个完整账户、28 条实际 bench；8 个 UNKNOWN。32 项测试通过；预检查 150,885 个目标单元；独立核验 26,292 条净值、17,148 笔成交、431,460 个执行目标单元。最大净值/现金误差分别为 1.09e-11 / 6.37e-12 美元。

三个候选假设已通过原生 API 标记 rejected，对应候选策略及不合格因子 disabled，保留历史 bench。对照仅为 exploring。现有长桥发布和保护文件散列未变；没有真实订单。

本轮是固定历史股票群体上的做多现金账户适配，不能宣称原论文全市场长短仓、博主完整策略或真实账户复现。共同样本每月 84–426 个发行人；财报可得性及完整窗口要求造成季节性覆盖变化。现有数据修订、身份/退市完整性、预热期及其他公司行动覆盖、容量、税务未全部验证。2026 年已观察历史不是独立样本外。

French 官方市场数据仅用于风险因子的市场超额收益和无风险利率输入，固定 202609 CRSP 文件版本；不能由汇总数据推断个股级复现。

## 复现与证据

原始来源和输入文件位于本地 ignored 目录，散列清单保留在可版本化 JSON 中。不要在覆盖已有 runtime 的目录重跑；先复制冻结批次到新的隔离位置并保留原始文件。外部下载若已变更，应报告散列不符而非覆盖冻结版本。

入口：[来源与公式差异](source_study.md)、[来源清单](source_catalog.json)、[冻结协议](protocol.json)、[输入及去重](prepared.json)、[全部结果](results_summary.json)、[独立核验](verification_main_v1.json)、[验收摘要](verification_summary.json)、[目标验收](requirement_audit.json)、[散列封存](completion.json)。各账户 run_dir 包含原生配置、代码、成交、行动/现金账、净值、工具回执及 bench 回读。
