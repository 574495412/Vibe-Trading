# ΔATO：源字段准入终止，未生成因子或账户

严格锚定字段组在 42 个决策月的三期组件／两期收入**存在性上界为每月 33–39 家**，合计 1,501 个 stock-month，低于沿用的 50 家准入门槛。已终止本候选的 source/input admission；这是数据与语义未准入，不是收益失败，也不表示 ΔATO 经济假设被否定。

本次实际脚本退出码为 **0**，重新读取并 SHA256 标识了 495 份既有 SEC CompanyFacts 和 495 份原生年报选择证明。原基准 14 个 financial artifacts 与 `variance_gap_budget_native_20261118_v1/protocol.json` 的固定 SHA **14/14 完全相同**。没有新 SEC／行情／分红／公司行动请求，没有计算 B、ATO、ΔATO，没有 factor_analysis、注册新因子、hypothesis、configuration、账户、收益或替代 NAV。没有修改原生 owner、Registry 或旧研究。

| 必要条件 | 严格锚定组 | 语义未准入的较宽组 |
| --- | ---: | ---: |
| 缓存中曾出现全部 8 组件及收入的 issuer | 100 | 142 |
| 同一份年度报告中曾出现全部 8 组件及收入的 issuer | 66 | 109 |
| 当前期组件及收入存在，月覆盖范围 | 37–42 | 64–71 |
| 组件 0/12/24 月及收入 0/12 月存在，月覆盖范围 | **33–39** | **53–63** |
| 上述三期条件合计 stock-month | 1,501 | 2,440 |
| 任一月份满足三期条件的不同 issuer | 43 | 74 |

右列只量化另一组候选标签的松上界，不能替代左列准入、不能用于构造经济结果。各列均为其**指定标签组**下的必要条件，并非所有未来可能字段映射的通用覆盖上界。别名一致性、报表范围、值冲突和最终分母有效性检查只会进一步缩小相应组的可用数量。

## 源口径与字段边界

固定参考源码是旧缓存 `financial_factor_expansion_20261105_v1/references/ChAssetTurnover.py.txt`，SHA256 `014746ad7af51e7b84fd754db7a0d55067903e0167a2f8ae7a567a360ab903c1`。其组件为 `rect+invt+aco+ppent+intan−ap−lco−lo`，平均当前与 12 月前组件余额后作为收入分母，再比较当前与 12 月前的 ATO。因此需要组件 0/12/24 月与收入 0/12 月。这里仅核对输入身份与存在，不执行该算式。上游 missing-zero 与 ppent carry 不移植到公共数据；缺失保留未知。

| 字段组 | 严格诊断所用标准标签 | 495 issuer 中单标签 EVER 数 |
| --- | --- | ---: |
| rect | `AccountsReceivableNetCurrent` | 335 |
| invt | `InventoryNet` | 323 |
| aco | `OtherAssetsCurrent` | 318 |
| ppent | `PropertyPlantAndEquipmentNet` | 469 |
| ap | `AccountsPayableCurrent` / `AccountsPayableTradeCurrent` | 360 / 60；并集 393 |
| lco | `OtherLiabilitiesCurrent` | 241 |
| lo | `OtherLiabilitiesNoncurrent` | 397 |
| intan 直接总额 | `IntangibleAssetsNetIncludingGoodwill` | 69 |
| intan 完整组件 | `IntangibleAssetsNetExcludingGoodwill` + `Goodwill`；或 finite-lived + indefinite-lived-ex-goodwill + goodwill | 385 / 464；finite 383 / indefinite 204 |
| sales | `Revenues` / `RevenueFromContractWithCustomerExcludingAssessedTax` / `SalesRevenueNet` | 409 / 351 / 232；并集 485 |

intan 总额与其明细不相加；组件路线必须全部存在且来自同一报告，缺 goodwill 或缺 indefinite-lived 不能补零。仅有限寿命无形资产不是完整 intan。

较宽组仅增加 rect 的 `ReceivablesNetCurrent`（125 家）、`AccountsAndOtherReceivablesNetCurrent`（32 家），及 aco 的 `PrepaidExpenseAndOtherAssetsCurrent`（213 家）。它们的范围仍待来源映射与报表验证：客户应收与全部流动应收并不自动等价，预付加其他流动资产与单列其他流动资产也不自动等价。`AccountsPayableAndAccruedLiabilitiesCurrent` 跨 ap/lco，未作为别名加入。没有用 Assets、CEQ 或另一 NOA 定义补齐。

## 只读筛法

1. 沿用 broad-factor protocol 的 `issuer_members`，仅取一个历史证券标签的 issuer，固定 495 家；不把 sec_raw 下的其他缓存文件扩大为新样本。
2. EVER 只检查既有 `us-gaap` 标签是否出现，是最松的上界，可能包含研究窗口之外的事实。
3. 同报告条件只取有限 USD、`10-K` / `10-K/A`、filed≤2026-09-30 的行。余额必须是 point，无 start；收入必须为 330–400 天年度 flow。八组件及收入按完全相同的 `(accn,end,form,filed)` 连接。只连接身份集合，不加减财务值。
4. 使用 operating-indicators 既有 66 个实际 XNYS 月末的 annual selection 身份（2021-03 至 2026-08）：最新已知财年／版本、acceptance+1h、550 天 freshness、支持年报形式。即使旧 sales/SGA 组合状态未知，也不继承其无关 SG&A 门槛，只使用选择的年报身份。
5. 42 个决策月为 2023-03 至 2026-08；按完整日历月 ordinal 取 0/12/24。必须八组件三期都有、收入两期都有。不压缩缺月，不取 fiscal comparative 代替先前月末可见状态，不回退旧年报，不前填，不补零。

这些缓存是当前 CompanyFacts 的历史 filing 标识，不认证历史 API first-seen vintage。该边界没有因本次诊断而改变。

## 每月三期必要覆盖

| 决策月 | 严格锚定组 | 未准入较宽组 |
| --- | ---: | ---: |
| 2023-03 | 38 | 60 |
| 2023-04 | 38 | 60 |
| 2023-05 | 37 | 58 |
| 2023-06 | 37 | 58 |
| 2023-07 | 37 | 58 |
| 2023-08 | 39 | 60 |
| 2023-09 | 39 | 60 |
| 2023-10 | 39 | 60 |
| 2023-11 | 39 | 62 |
| 2023-12 | 39 | 62 |
| 2024-01 | 38 | 59 |
| 2024-02 | 37 | 57 |
| 2024-03 | 38 | 58 |
| 2024-04 | 35 | 55 |
| 2024-05 | 35 | 54 |
| 2024-06 | 35 | 54 |
| 2024-07 | 35 | 54 |
| 2024-08 | 35 | 54 |
| 2024-09 | 35 | 54 |
| 2024-10 | 34 | 53 |
| 2024-11 | 34 | 55 |
| 2024-12 | 34 | 55 |
| 2025-01 | 34 | 54 |
| 2025-02 | 39 | 63 |
| 2025-03 | 38 | 62 |
| 2025-04 | 35 | 59 |
| 2025-05 | 34 | 57 |
| 2025-06 | 34 | 57 |
| 2025-07 | 34 | 57 |
| 2025-08 | 34 | 58 |
| 2025-09 | 34 | 58 |
| 2025-10 | 34 | 58 |
| 2025-11 | 34 | 60 |
| 2025-12 | 34 | 61 |
| 2026-01 | 33 | 58 |
| 2026-02 | 37 | 62 |
| 2026-03 | 37 | 62 |
| 2026-04 | 34 | 59 |
| 2026-05 | 34 | 59 |
| 2026-06 | 34 | 59 |
| 2026-07 | 34 | 59 |
| 2026-08 | 33 | 58 |

## 原生构件、去重与证据

原生 `annual_operating_inputs.py` 已有年报时钟、年度收入和准确月历 lag 规则，`annual_investment_inputs.py` 已有独立字段的同报告 point 检查。它们可作为以后准入成功的字段扩展参照；本次没有新增 helper。旧 sales helper 的 SG&A start 冲突及旧 GP helper 的 COGS start 冲突不能作为本候选的输入门槛。

只读 Registry metadata 扫描为 599 loaded / 0 failed，未发现 asset-turnover／NOA／ΔATO metadata 命中。旧 PS 总资产周转二值、另一 NOA 参考源码及 Altman X5 不构成本内核已完成的原生因子证据；此项没有调用任何 factor compute。

`protocol.json` 明确披露：最早只读 in-memory presence 数已经观察，本 protocol 记录的是持久化诊断复跑的规则，**不是事前经济假设冻结**。`audit_presence.py` 仅写本目录的 `inventory.json`；实际完整 stdout/stderr 留在 `diagnostic.log`。inventory 含 495+495 输入文件 SHA、组件原始 taxonomy 定义、逐 issuer 必要条件布尔值、逐月计数、原生构件只读 SHA、14 个原基准财务文件的 exact 比对。

实际诊断命令为 `.venv/bin/python agent/research/asset_turnover_source_admission_native_20261118_v1/audit_presence.py`。脚本保护既有 inventory，重复执行会拒绝覆写。初次封存核对发现 README 两格手工转录错误，失败退出码及原差异保留在 `verification_initial_failure.log`；只校正 README，源 inventory 与诊断不变。最终逐 issuer 布尔重计数、42 行表格、原生 owner SHA 和原 14 个财务 SHA 核对见 `seal.json`。本 checkpoint 的 source/input 诊断已完成，用户的 50%/25% 研发目标没有因本项而达成。
