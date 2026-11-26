# 港股扩池与长区间验证：21 日加速度及周期/阶段组合

**长区间未重复出上一轮短窗口的强信号。** 股票池从 10 只扩大为港交所 2019 年末完整 50 只固定历史队列，保留后来退市的恒生银行和停牌的碧桂园。行情从 2018 年起预热，评估 2021-01-04 至 2026-09-30；2021–2023 与 2024–2026 分开重放，不能称为独立 OOS。

完成 1,680 次原生 factor_analysis；124 个原生账户尝试，59 个完整完成并读回实际 bench，65 个保持 UNKNOWN。失败运行的部分成交与净值不作为完整收益，未部署或下单。

## 加速度与持有周期

|股票池|预测交易日|平均 Rank IC|IR|非重叠观测|
|---|---:|---:|---:|---:|
|expanded50|5|-0.0019|-0.0089|282|
|expanded50|10|0.0040|0.0194|141|
|expanded50|21|0.0125|0.0603|67|
|expanded50|42|-0.0048|-0.0212|33|
|expanded50|63|0.0710|0.2923|22|
|original10|5|-0.0283|-0.0713|282|
|original10|10|-0.0282|-0.0707|141|
|original10|21|0.0380|0.0953|67|
|original10|42|-0.0201|-0.0525|33|
|original10|63|0.0576|0.1232|22|

50 只队列中，21 日平均 IC≈0.0125、IR≈0.0603，未达到此前冻结的描述性门槛；63 日 IC 较高但 IR 仍不足，不能据此宣布 63 日最优。10 只旧队列在同一长区间也明显弱于上一轮约 14 个月的筛选结果。股票池、区间和每次观测数量不同，不把差异解释为扩池的因果效果。

![因子、周期与组合](factor_horizon_ic.png)

## 21 日加速度：时间与行情阶段

|切片|平均 IC|IR|观测数|
|---|---:|---:|---:|
|train|0.0191|0.1038|35|
|replay|0.0196|0.0885|31|
|trend|0.0656|0.3814|13|
|range|-0.0127|-0.0574|7|
|risk|0.0016|0.0073|47|
|2026|0.1871|1.0413|8|

21 日加速度正 IC 比例仅 46.27%。原生分组诊断的 G1–G5 末值依次为 1.0470、2.0932、1.6569、1.8812、1.2166，缺乏正向单调性。这里是非重叠标签的费用前分组诊断，不是可执行账户净值；小样本条件切片也不用于复利宣称收益。

上涨阶段略强，风险阶段接近零，震荡及 2026 单段样本偏少；2026 较高 IC 不能取代整个区间的弱证据。跨越时间切分点的标签不计入任一重放段，因此分段加权均值不必等于全区间均值。

补充原生 BH 检验覆盖本轮 1,680 次 IC 检验，5% FDR 下通过 0 项。t 检验采用 IC 独立性的简化假设，BH 另有相关性条件；只作为筛选风险诊断，不保证实际 FDR 或账户收益显著。

## 原生账户与失败

HKD100,000，股票 Top5、80% 目标预算；同周期比较加速度单因子、固定三因子、按周期组合、阶段切换、已完成标签 IC 学习。expanded50 测试 5/10/21/42/63 日真实调仓；original10 在 21 日做同 Top5 匹配对照；2800 为 80% 初始预算买入持有。每项保留标准/压力费用及未知应收毛额/零估值四情景。当前整手表只作历史数量情景，不能证明 2021–2026 连续规则。

|股票池|调仓日|方法|标准毛额净 CAGR|压力毛额净 CAGR|标准毛额回撤|完整情景数|
|---|---:|---|---:|---:|---:|---:|
|benchmark|21|benchmark|0.55%|0.41%|34.56%|4/4|
|expanded50|5|acceleration|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|5|horizon|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|5|learned|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|5|stage|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|5|static|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|10|acceleration|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|10|horizon|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|10|learned|1.10%|-3.16%|14.58%|4/4|
|expanded50|10|stage|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|10|static|0.48%|-2.95%|15.83%|4/4|
|expanded50|21|acceleration|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|21|horizon|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|21|learned|3.51%|1.62%|6.68%|4/4|
|expanded50|21|stage|4.85%|1.86%|8.17%|4/4|
|expanded50|21|static|UNKNOWN|0.30%|UNKNOWN|3/4|
|expanded50|42|acceleration|0.23%|-0.23%|22.36%|4/4|
|expanded50|42|horizon|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|42|learned|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|42|stage|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|42|static|UNKNOWN|UNKNOWN|UNKNOWN|1/4|
|expanded50|63|acceleration|UNKNOWN|1.21%|UNKNOWN|3/4|
|expanded50|63|horizon|4.63%|4.43%|7.09%|4/4|
|expanded50|63|learned|UNKNOWN|UNKNOWN|UNKNOWN|2/4|
|expanded50|63|stage|UNKNOWN|UNKNOWN|UNKNOWN|0/4|
|expanded50|63|static|6.57%|5.42%|10.85%|2/4|
|original10|21|acceleration|3.33%|2.08%|9.11%|4/4|
|original10|21|horizon|7.59%|4.91%|9.19%|4/4|
|original10|21|learned|7.80%|7.21%|9.95%|4/4|
|original10|21|stage|6.86%|4.13%|8.01%|4/4|
|original10|21|static|6.68%|5.70%|10.44%|4/4|

### 完整情景的成本与应收敏感性

|扩池组合|标准毛额 CAGR|压力毛额 CAGR|标准零估值 CAGR|压力零估值 CAGR|标准/压力零估值回撤|
|---|---:|---:|---:|---:|---:|
|21 日 stage|4.85%|1.86%|2.65%|0.92%|10.58%/12.62%|
|21 日 learned|3.51%|1.62%|1.88%|-0.14%|10.27%/11.51%|
|63 日 static|6.57%|5.42%|UNKNOWN|UNKNOWN|UNKNOWN/UNKNOWN|
|63 日 horizon|4.63%|4.43%|3.56%|2.95%|8.59%/8.93%|

63 日 horizon（低波动/风险调整动量）四情景完整，净年化约 2.95%–4.63%，回撤约 6.97%–8.93%；它不含加速度，不能作为加速度有效的证据。63 日 static 的零估值账户失败，不能只取毛额账户认定稳健。21 日阶段切换在费用与应收零估值共同压力下年化约 0.92%，学习组合约 -0.14%。这些是本轮内观察结果，不是挑选后的独立验证。

应收毛额仅计入净值、没有当作可花资金；零估值也不等于确认损失或实际分红为零。2800 的同口径控制保留相同现金及股息限制；不能把这一 80% 初始预算控制称为市场指数本身的总回报。各策略实际持仓敞口不同，均值见 account_summary.csv，收益/回撤差异未做风险暴露匹配。

### 调仓间隔与实际持有时间

预测标签的 h、调仓间隔 h 与已成交持仓年龄是不同概念：连续入选会继续持有，整手、现金与结算也会改变实际持仓。以下只展示标准成本/毛额完整原生账户；原生 metrics 的旧字段 avg_holding_days 实际来自 avg_holding_bars，日频这里按交易 bar 解释。

|组合|调仓交易日|已平仓交易平均持有 bar|平均股票总敞口|2021–2023 累计收益|2024–2026 重放累计收益|
|---|---:|---:|---:|---:|---:|
|stage|21|39.0|29.78%|11.32%|17.90%|
|learned|21|41.2|27.99%|15.15%|5.82%|
|horizon|63|105.4|25.94%|12.97%|14.79%|

实际平均股票敞口约 26%–30%，明显低于 80% 目标预算，所以较小回撤不能直接解释为单位风险效率优于基准。分段是同一连续原生净值路径的拆分，未在分界重新清仓或重置资金，仍是历史重放。

主要失败原因（完整逐账户回执见 results.json）：

- 15 个：`ValueError: UNKNOWN_CAPACITY_LIMIT:0151.HK:2023-11-28 00:00:00:quantity=3000.0:limit=2807.0`
- 9 个：`ValueError: MISSING_HELD_SECURITY_BAR:2007.HK:2024-04-02`
- 8 个：`ValueError: UNKNOWN_CAPACITY_LIMIT:0101.HK:2026-02-20 00:00:00:quantity=2000.0:limit=1449.952`
- 6 个：`ValueError: UNKNOWN_CAPACITY_LIMIT:0151.HK:2024-09-16 00:00:00:quantity=2000.0:limit=1772.029`
- 4 个：`ValueError: UNKNOWN_CAPACITY_LIMIT:0151.HK:2023-10-03 00:00:00:quantity=2000.0:limit=1062.3600000000001`
- 4 个：`ValueError: UNKNOWN_CAPACITY_LIMIT:0151.HK:2025-10-08 00:00:00:quantity=1000.0:limit=987.899`
- 4 个：`ValueError: UNKNOWN_CAPACITY_LIMIT:0151.HK:2022-12-28 00:00:00:quantity=3000.0:limit=2439.413`
- 4 个：`ValueError: UNKNOWN_CAPACITY_LIMIT:0151.HK:2023-12-29 00:00:00:quantity=3000.0:limit=2160.15`
- 3 个：`ValueError: UNKNOWN_CAPACITY_LIMIT:0151.HK:2021-12-30 00:00:00:quantity=2000.0:limit=1876.525`
- 3 个：`ValueError: UNKNOWN_CAPACITY_LIMIT:0151.HK:2025-10-08 00:00:00:quantity=2000.0:limit=987.899`
- 2 个：`ValueError: UNKNOWN_CAPACITY_LIMIT:0151.HK:2024-09-16 00:00:00:quantity=3000.0:limit=1772.029`
- 2 个：`ValueError: UNKNOWN_CAPACITY_LIMIT:0083.HK:2026-02-20 00:00:00:quantity=2000.0:limit=1313.539`
- 1 个：`ValueError: UNKNOWN_CAPACITY_LIMIT:0151.HK:2025-10-08 00:00:00:quantity=3000.0:limit=987.899`

UNKNOWN 表示该完整账户缺乏成立的收益证据，不等于已证明亏损。没有提高成交量参与率、移除失败股票、免除实物分派或把未完成清仓当作成功。HKD100,000/Top5 的单股预算为约 HKD16,000，部分高价整手会被原生分配器舍弃，实际敞口与名义股票数另见账户指标表。

## 原生扩展与数据核验

本轮在既有原生现金账户模块增加显式港股现金合并契约：已公告停止交易期间只保留最后观察到的估值、不生成报价或交易；生效日按每股 HKD155 转为不可花用应收。公告仅给支付/寄出最迟日期，没有把它当作本账户实际到账日期。终点仍停牌或交付尚未完成时保持失败，未通过过期报价强制平仓。未声明该契约的港股非现金行动保持原有 fail-closed 行为。

现金合并的独立原生技术验证使用真实冻结报价：毛额与零估值各完成 1 个实际 bench；终点落在停牌期的用例按预期失败且无 bench。它们不计入 124 个策略场景。首次技术尝试因 ETF 预算不足一整手而未产生已平仓交易、bench 被跳过；保留该失败，第二次仅调整技术用例预算以覆盖完整流程。

还区分未持仓的非终止型未知行动与终止事件，避免一次已过去、未持有的未知行动永久删除公司。腾讯京东/美团实物分派已计入经济信号指数；账户若持有却缺交付、碎股和现金证据，仍原生失败。拆股份额来自显式事件，不从复权系数推断股数；煤气历史股息单位修复及各输入缺口记录在数据文件和代码中。

对照 HKEX 全日停市公告，统一剔除 2023-07-17、09-01、09-08。原始供应商占位行保留。Yahoo 零成交量占位收盘不能用来推翻有成交的主报价；双方都有真实成交时仍未解决的差异保持未知。两次早期诊断尝试保留，正式证据为 diagnostics_v3 和 accounts_v1。

学习器最少 12 条已完成的非重叠标签，训练窗为 max(504,14×h) 个交易日。这是在查看扩池因子结果前修复的样本容量问题：固定 504 日根本容不下 42/63 日的 12 条标签。保存每次权重、状态、成熟标签数量和回退原因，并扰动未来行情/标签确认前缀不变。

完整账户核对 83,308 行净值、7,187 笔成交、2,992,028 个目标权重单元；108 项相关测试通过。Registry/factor_analysis/假设/配置/SignalEngine/backtest/关联/实际 SQLite bench 是主要证据；账本脚本只核对已发生的原生记录，不产生替代模拟收益。

## 来源与边界

[HKEX 2019 Fact Book，PDF第33页](https://www.hkex.com.hk/-/media/HKEX-Market/Market-Data/Statistics/Consolidated-Reports/HKEX-Fact-Book/HKEX-Fact-Book-2019/FB_2019.pdf) 确定历史 50 只队列；[HSBC 私有化文件](https://www.hsbc.com/investors/hsbc-proposal-to-privatise-hang-seng-bank) 支持恒生银行事件。主报价为冻结腾讯数据；Yahoo 为对照及股息/拆股事件源，恒生银行股息以 Digrin 与 S&P Global 表交叉核对。当前供应商历史修订、固定队列与公司行动缺口仍限制结论；不能声称全港股无偏复现或真实容量已认证。

下一步证据缺口：取得历史整手和券商实际公司行动到账/交付证据；在原生分配器内验证整手容量约束下的部分成交与未成交保留规则；扩展固定队列之外的历史纳入/退出股票，并把任何新规则另冻协议再完整回测。当前 65 个失败不会被这些计划覆盖为成功。

Vibe-Trading 0.1.18 原生工作流配合明确标注的本地现金账户、完整目标面板、因子阶段组合扩展。不把本地新增接口称作上游功能，不将旧独立账户追认为原生回测。当前结果不支持进入部署。

[协议](protocol.json) · [股票池](universe.json) · [完整账户及失败](results.json) · [统计修正](selection_risk.json) · [诊断指标及分组](diagnostic_summary.csv) · [账户指标](account_summary.csv) · [数据质量](data_quality.json) · [诊断核验](diagnostic_verification.json) · [生命周期](lifecycle.json)。
