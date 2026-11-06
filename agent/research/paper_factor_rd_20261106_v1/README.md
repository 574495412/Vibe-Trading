> 2026-11-06 公司行动更正：部分原生账户将供应商价格调整系数错误计为拆股，受影响记录已禁用，不能再用于历史排名。原始数值保留供审计；范围见 [影响清单](../conservative_native_20261106_v1/previous_action_impact.json)。ETF 对照及未触及这些事件的账户须分别判断。

# 论文因子原生研发：两项候选均未通过

已按项目官方工作流完成论文读取、公式提取、Registry 实现、原生因子分析、假设/配置/SignalEngine/回测/bench 记录。新增公式与账户适配为明确标注的本地扩展。两项候选按冻结门槛淘汰；本轮没有验证出能提高收益的新因子。

论文来源：[Bali 等（2011）MAX](https://pages.stern.nyu.edu/~rwhitela/papers/max%20jfe11.pdf)、[Da 等（2014）FIP](https://academicweb.nd.edu/~zda/Frog.pdf)。详细公式、原论文与本地适配差异见 [source_study.md](source_study.md)。52 周高点、毛利率已研究过，本轮不重复算作新候选。

## 原生因子检验

45 个月末，下一月调整收盘价毛收益标签。MAX 在共同样本检验；FIP 仅在 PRET 动量赢家组检验；PRET 是匹配对照。预设要求 IC > 0.03、IR > 0.5、正 IC 比例 > 55%。

| 因子 | 平均 IC | IR | 正 IC 比例 | 结论 |
|---|---:|---:|---:|---|
| MAX_LOW | -0.0483 | -0.2561 | 46.67% | 未过门槛 |
| FIP_CONT | -0.0014 | -0.0073 | 46.67% | 未过门槛 |
| FIP_PRET | 0.0337 | 0.1664 | 57.78% | 未过门槛 |

MAX 方向与论文假设在本地样本中相反；FIP 条件 IC 接近零且分组不单调。保留失败方向，不翻转符号、调整窗口或组合救活。该结论针对本地适配样本，不是否定论文原始全市场长短仓结果。

## 同契约原生账户

USD 10,000；2023-01-03 至 2026-09-30；整股、无杠杆、结算现金、公司行动、末日扣费平仓。标准成本为佣金 30 bp / 最低 $1，滑点 10 bp；压力为 60 bp / $2 / 20 bp。CAGR 按实际日历时间计算，原生 252-bar annual_return 另列 JSON。下表为毛额应收款情景；未知到账资金不能用于买入，零估值情景也全部保留。

| 账户 | 标准 CAGR | 压力 CAGR | 标准最大回撤 | 标准相对 SPY |
|---|---:|---:|---:|---:|
| MAX_LOW | 未知 | 未知 | 未知 | 未知 |
| FIP_CONT | 8.26% | 4.57% | 13.45% | -12.68 pp |
| FIP_PRET | 17.83% | 14.08% | 19.03% | -3.11 pp |
| COMMON_EQ | 未知 | 未知 | 未知 | 未知 |
| SPY | 20.94% | 20.50% | 18.40% | +0.00 pp |
| MTUM | 23.88% | 23.50% | 20.74% | +2.95 pp |

MAX_LOW：ValueError: UNRESOLVED_MATERIAL_ACTION:WBA.US:2025-08-28:CASH_AND_CONTINGENT_RIGHT。未删股或填零以补全收益。

COMMON_EQ：ValueError: UNRESOLVED_MATERIAL_ACTION:PARA.US:2025-08-07:CLASS_B_ELECTION_MERGER。未删股或填零以补全收益。

FIP 相对纯动量对照的增量，逐情景记录如下：

| 成本 | 未知款估值 | FIP − PRET CAGR |
|---|---|---:|
| standard | gross | -9.57 pp |
| standard | zero | -9.69 pp |
| stress | gross | -9.50 pp |
| stress | zero | -9.77 pp |

## 工程修复与验收

独立目标检查发现 v1 SignalEngine 在报价结束后仍前填可选标记，使已结束序列污染其他股票的赢家组规模和排名。已修复为缺少当前报价即不可选；论文公式、冻结样本、成本、持仓数和门槛均未改。旧批次记录和 bench 保留并全部标记失效，以 main_v2 为主证据。

最终 24 个场景：16 个完整原生账户 / 16 条实际 bench，8 个因未解决行动保持 UNKNOWN。28 项测试通过；预检查 86,220 个目标单元。已完成账户独立核验 15,024 条净值、6,308 笔成交及 172,800 个执行目标单元；最大净值误差 1.09e-11 美元。

研究库中的两项候选假设已 rejected、对应策略及未达标因子已 disabled，历史 bench 保留。未完成的对照仍为 unknown。现有长桥发布及保护文件散列一致，本轮未提交真实订单。

## 证据边界

这是固定历史群体、月度做多现金账户适配；不是 CRSP/Compustat 全市场原样复现，也未验证独立样本外。共同样本每月 84–426 家，FIP 先限制动量前五分之一，缺额留现金。公司行动与缺失标签、数据修订、费用、小账户整股约束、税务、容量均可能影响结论。通过原生工作流保证的是流程可核验，不保证超额收益。

证据入口：[冻结协议](protocol.json)、[准备及去重散列](prepared.json)、[逐账户结果](results_summary.json)、[独立核验](verification_main_v2.json)、[核验摘要](verification_summary.json)、[修复记录](correction_record.json)。JSON 中的 run_dir 指向实际原生配置、日志、成交、行动/现金账、日净值、工具回执和 bench 回读。
