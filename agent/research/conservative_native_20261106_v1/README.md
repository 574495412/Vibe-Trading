# Conservative Formula 原生研究与公司行动修复

2026-11-06。**两个冻结改编版本均未胜过当前组合或强 ETF 基准，不采用为当前策略替代。寻找显著更优股票策略的总目标尚未完成。** 本轮没有调参挽救失败，没有下单、部署或修改运行服务。

另发现并修复原生研究输入生成器的公司行动错误：将供应商价格调整系数当作拆股倍数，甚至和分拆子股权益重复入账。已检查三个研究批次的 84 份实际账户日志，禁用 21 份受影响记录，保留原始日志与 bench。上轮 SUE 的 24 份完整账户没有触及这项错误；这不是对所有工程结果的全面认证。见 [影响清单](previous_action_impact.json)。

## 统一账户结果

2023-04-03—2026-09-30，共 877 个交易日；初始 USD 10,000、无杠杆、整股、卖出优先、只用已结算现金、次日开盘交易及期末清仓。股票方案季度调仓；ETF 和当前 QUAL/MTUM 各 50% 组合保留月度调仓。现有价格历史从 2020 年开始，首次季度组合必须等待完整 36 个月收益，因此本表不能直接与上轮 2023 年 1 月起的年化混排。

标准手续费成交额 30 bp、最低 USD 1，滑点 10 bp；压力成本为 60 bp、最低 USD 2、滑点 20 bp。净收益已扣这些费用，分红采用税前金额；未计预扣税、个人税、现金利息及容量。年化统一为日历 CAGR，原生 252 观察值年化另留存于 verification 文件。

| 策略 | 标准成本净年化 | 最大回撤 | 平均股票仓位 | 压力成本净年化 |
|---|---:|---:|---:|---:|
| QQQ | 27.29% | 22.44% | 98.57% | 27.08% |
| MTUM | 26.80% | 20.75% | 99.09% | 26.38% |
| INCUMBENT | 22.86% | 19.19% | 98.39% | 22.37% |
| SPY | 20.13% | 18.18% | 97.04% | 19.93% |
| MOM10P | 13.16% | 14.23% | 56.23% | 10.49% |
| NPY10P | 11.61% | 16.06% | 78.44% | 10.28% |
| CF10P | 8.85% | 10.40% | 64.76% | 7.53% |
| CF100 | 3.17% | 3.22% | 30.88% | 1.59% |

CF100 保留 100 只目标持仓；CF10P 保留原选股比例，在本地共同池中每季选择 42–44 只。二者均先选最低波动的一半，再在其中平均动量与净派息排名。MOM10P、NPY10P 是同池、相同 10% 数量和季度调仓的单因子对照。

所有完整账户都满足最大回撤 35% 条件。CF10P 的标准成本年化比当前组合低 14.01 个百分点，比同池动量低 4.31 个百分点。净派息与动量简单放进低波动筛选，未在本账户中产生收益优势。

CF100 平均只有 30.88% 的资金形成股票仓位，CF10P 为 64.76%。整股最低购买金额、每只股票目标预算及卖出资金结算限制均会影响成交，日志保留未成交和被舍入目标；尚未用反事实实验分解各自影响，不能把全部弱收益归因于单一原因。结果是该 1 万美元现金账户改编的结果，不能推广为原作者方法在其他资本规模或交易制度下无效。

## 未知应收款及未完成对照

付款时间未知的现金应收款分别按毛额和零估值建模，均不可花用。下表展示敏感性；候选落后结论不变。

| 策略 | 标准成本毛额估值 | 标准成本零估值 | 压力成本毛额估值 | 压力成本零估值 |
|---|---:|---:|---:|---:|
| CF100 | 3.1734% | 3.1699% | 1.5928% | 1.5437% |
| CF10P | 8.8493% | 8.8493% | 7.5296% | 7.5296% |
| MOM10P | 13.1615% | 13.1027% | 10.4863% | 10.4088% |
| NPY10P | 11.6117% | 11.6117% | 10.2761% | 10.2761% |

LOWVOL10P 四个情景因 K 2023-10-02 分拆缺少可用子股报价/交付合同中断，不能把供应商 1.065 调整系数当成母股拆分。COMMON_EQ 四个情景因 WBA 2025-08-28 现金加或有权利未完成建模而中断。保留 UNKNOWN，无完整年化、无成功 bench，没有删掉这些股票。

首轮共 40 次原生运行，其中 24 完整、16 中断。随后仅补齐两个失败对照的原始并购条款，重跑 8 次：DFS 每股换 1.0192 COF，MRO 每股换 0.255 COP。最终 40 个比较情景中 **32 完整、8 未知**；累计 48 次运行，原始 16 次失败全部保留。没有根据净收益改选股、权重、阈值或费用。

## 来源和本地改编

原始研究为 Blitz 与 van Vliet (2018), *The Conservative Formula: Quantitative Investing Made Easy*, [SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3145152)。原作者[数据页](https://www.paradoxinvesting.com/data/)确认季度、大盘、低波动与派息/动量构建方向。

SSRN/PDF 下载受限；实际阅读了网上重载的原文方法段，并保存来源卡与获取记录，**未取得可认证的原版 PDF 字节**。原生 read_document 读取的是明确标注的本地方法卡，不能当成已完整导入论文。来源段落指出：每时点最大 1,000 家、36 个月收益波动、低波动 500 家、组内平均 12−1 动量与 NPY 名次、选 100 家等权、季度调整，不做行业中性化。

具体计算和未明确细节均事先写入 protocol.json：

- LOWVOL：最近 36 个完整月收益的负总体标准差，正月收益截顶 500%；输入为供应商调整后价格。
- MOM：上月末价格/12 个月前月末价格−1，要求完整 13 个月价格。它是已有价格动量的月历采样版本，不是新经济因子。
- NPY：过去 12 个月分红/当期价格＋1−当前股数/最近 24 个月股数均值。原文使用最新股数相对 24 个月均值，不能偷换成现金回购减发行；包括当前月份、分红窗口及平手按 CIK 是明确的本地约定。

本地使用 2022 年固定历史 500 发行人集合（498 家关联 SEC），不声称实现原文动态最大 1,000 股池。排除多上市股类、未知因子、无当前有效报价或已知终止状态后，每季共同池 415–431 家。

股数使用 SEC DEI 点时披露股数，最新报告按接受时间加一小时生效，观察日至决策日最多 183 天；不以加权平均股数替代，不回退缺少股数的最新报告。NPY 必须有连续 24 个快照，窗口最早股数观察日至决策间发生已生效供应商单位事件则记未知，不猜测换算。当前捕获 companyfacts 的 accession 时钟不等于历史 API 快照，也未逐份认证全部原始财报。

派息因子使用同供应商单位的过去分红与当前价格，要求完整月内交易日。明确的供应商零值被当作本研究的无分红观察，并非逐家公司确认的零分红事实。ETN 与 MKTX 的供应商除息日期存在月内差异，账户继续用已有来源支持的日期；对季度末过去 12 个月分红合计没有改变。K 的非现金分拆没有当作账户现金分红，NPY 对应单位窗口已排除。

## 原生实现与修复

新增原生 registry 组件 `core_equity_lowvol36m`、`core_equity_mom12m`、`core_equity_npy24m`，均处于 research；通过 factor_analysis，再走 hypothesis→config→SignalEngine→backtest→实际 bench 回读。没有外建账户模拟器作为收益证据。

新增原生输入适配器 `agent/backtest/engines/corporate_action_inputs.py`，并接入此前错误的 prepare_inputs.py：已知分拆只记录子股交付；未知非整数/反向调整默认 unsupported；已有整数正向拆股保留明确的研究模型标签，不能冒称全数经过发行人法律认证。WRB 的真实 3-for-2 股份拆分用原始发行人条款单独接入，因此没有把所有非整数系数都删除。

本轮另补 IPG→OMC 与 HON→SOLS。依据 [Omnicom 完成公告](https://www.omc.com/newsroom/omnicom-completes-acquisition-of-interpublic-forming-the-worlds-leading-marketing-and-sales-company-built-for-intelligent-growth-in-the-next-era/) 和 [Honeywell 完成公告](https://www.honeywell.com/us/en/news/press-releases/2025/10/honeywell-completes-spin-off-of-solstice-advanced-materials)，沿用本账户的分拆/并购交付模型：在声明的生效交易日收到权益、下一开盘卖出新增子股，包括零碎部分的现金等价处理。它不是券商真实交付或实际零股补偿证明。

DFS/MRO 修复条款分别核对了 [Capital One 原始披露](https://www.investor.capitalone.com/disclosures/regulatory-disclosures) 与 [ConocoPhillips 完成公告](https://www.conocophillips.com/news-media/story/conocophillips-completes-acquisition-of-marathon-oil-corporation/)，并绑定此前保存的生命周期来源。新请求被 403 拒绝的收据也保留，未将拒绝页面冒充发行人文件。首轮完整账户没有触及这两个被修复事件，修复不改变那些完整账户的经济结果。

## 验证与研究状态

- 原生累计 48 次调用，实际持久化 32 条成功 bench；核对 28,064 条净值、7,324 笔成交，所有完整账户现金和净值对账通过。
- 独立核对 39,564 个季度目标单元，37,160 个股数可得时点，1,231 个原始输入文件哈希。
- 独立标量公式复算：低波动 21,904、动量 33,784、NPY 24,543 个值。
- 合并测试 32 passed；132 条已有 FIP/MAX 月份时区警告，未出现测试失败。Ruff 和 git diff --check 通过。
- 因子诊断只有 14 期。MOM IC=0.068427、IR=0.6158；NPY IC=0.030346、IR=0.3629；低波动 IC=−0.012937；低波动半池内组合 IC=0.061339、IR=0.5541。组合与全池诊断覆盖不同，不可直接混为收益排名。较好的预测 IC 没有转化为本账户的优胜净收益。
- 通过原生 API 完成 112 次生命周期操作/回读；8 个 CF 替代假设 rejected、对应策略 disabled；8 个旧中断对照标为被修复运行替代，bench 和初始错误仍保留。未以 IC、OOS 或前向收益增设历史排名门槛。

核心证据：[冻结规则](protocol.json)、[执行修复一](execution_contract.json)、[执行修复二](execution_contract_v2.json)、[最终账户核对](final_verification.json)、[初始核对](verification.json)、[因子结果](factor_results.json)、[生命周期](lifecycle_summary.json)、[测试](final_test_results.txt)。大体积原始输入及运行数据库保留在本地 inputs/、runtime/，不随小型 JSON 自动具备可重建性。

核验命令（仓库根目录，依赖保留的本地输入和原生运行文件）：

```sh
.venv/bin/python agent/research/conservative_native_20261106_v1/verify.py
.venv/bin/python agent/research/conservative_native_20261106_v1/verify_repairs.py
PYTHONPATH=agent .venv/bin/python -m pytest -q agent/tests/factors/test_conservative_monthly.py agent/tests/factors/test_core_registry.py agent/tests/test_corporate_action_inputs.py agent/tests/test_us_equity_execution_contract.py agent/research/conservative_native_20261106_v1/test_inputs.py
```

后续研究应分别处理两件事：港股原来源方案的数据与整手合同；以及这些多股票源策略在小额现金账户下的资金利用率。后者需要先冻结独立账户对照，不能修改本轮失败曲线。本轮没有重跑港股，也没有证明全工程历史最优。
