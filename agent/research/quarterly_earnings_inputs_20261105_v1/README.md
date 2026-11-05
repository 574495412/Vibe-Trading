# 季度利润与收入改善：新因子输入

已新增两项输入，并完成独立原始数据计算复核；尚未计算这两项输入的策略收益，不能据此称为更强策略。

- EQ：同份报告中，当季归属母公司净利润减去上年同季净利润，再除以当期总资产。
- SQ：同份报告中，当季收入减去上年同季收入，再除以当期总资产。

使用2022年末固定500个历史发行人、45期、22,500个发行人月份作为完整分母。EQ可用15,658个，覆盖69.59%；SQ可用14,225个，覆盖63.22%。保留亏损及亏损收窄的正向变化，不将缺失收入或利润置零。

## 它们增加了什么信息

相比原年度盈利水平，新输入衡量近期季度的同比变化。在每对输入共同可用、每个固定历史行业至少10家公司的范围内，EQ与原质量Q行业排名相关性中位数为0.037，与年度现金流改善C为0.165，与M12动量为0.285；SQ与M12为0.315，EQ与SQ为0.408。这说明信息不完全重复，不证明它们能预测收益。

五项EQ/SQ/Q/C/M12共同可用、再应用行业最小数量规则后，每期仅63—318家公司。范围有明显季节性：每年3月多数公司最新文件为年报，通常不直接提供完整的单季比较。不能把这个范围当成始终覆盖500家公司，也不能把较少的样本自动认定为失败。

## 数据规则与限制

按报告期末、SEC受理时间加1小时、申报号依次选择当时最新的10-K/10-Q等报告，包含修订。只接受同一申报中的75—105天单季区间，当前季度必须结束于该报告期末；同比起止日期分别相隔350—380天，季度长度差不超过7天。资产必须是同份报告同一期末的唯一正值。报告期末超过183天或已有证券生命周期、交易限制时保持未知。

收入三个标准标签存在不同值时记冲突，不拼加组件或按有利数值挑选。该问题影响1,793个发行人月份。年报缺少单季数据时不把全年、累计九个月当季度，也不做跨报告“全年减九个月”估计。该严格选择规则会让已知旧季度信息在最新年报出现时暂时不可用于这两个输入；这是明确的本地输入定义，后续组合必须报告相应范围变化。

净利润同比变化可能包含资产出售、投资公允价值、税收或收购影响，不等于有机经营增长。金额除以资产避免了跨期每股单位的直接混用，但不消除并购和会计口径变化。当前SEC API捕获版本有来源申报号和披露时钟，仍不是逐日历史API快照；本批没有逐一认证7,858份季度/年度原始HTML。

## 学习来源与改编

直接从GitHub固定提交`9f053398c4995651d822e90d81526d0644c6f3e5`下载三项OpenSourceAP实现，保留响应、哈希和GPL-2.0来源；仅阅读，没有执行或复制外部实现。

- [EarningsSurprise](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/EarningsSurprise.py)先计算季度每股盈利同比变化，再扣除历史漂移并按历史意外波动标准化。这里没有取得同口径Compustat `epspxq`和完整的季度意外历史。
- [RevenueSurprise](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/RevenueSurprise.py)使用每股收入、历史漂移和波动，不是单纯收入增速。
- [EarningsStreak](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/EarningsStreak.py)依赖有日期的IBES实际值和一致预期。SEC实际财报不能替代当时分析师预期。

因此本地名称是“季度改善”，没有冒称复现学术盈利意外、收入意外或分析师修正因子。EPS输入覆盖调查也保留，但尚未作为因子使用。

## 核验结果

独立实现从原始SEC JSON重建22,410个决策时点的最新申报选择，检查7,858份选中申报，使用精确分数计算核对44,820个已关联发行人的因子值或未知状态，以及180个未关联发行人的未知状态。1,239份原始JSON文件哈希匹配。

四项行为测试通过：防止累计数据冒充季度、支持53周财年的日期平移、保留收入标签冲突、正确处理亏损收窄及失效/缺失状态。第一轮覆盖脚本误用了上一版本字段名，未写出发行人结果；初始脚本、计划和错误日志保留，v2只改用已有的`eligibility_exclusion`字段。输入公式没有据收益调整。

本批未新增候选组合、交易目标、模拟账户或实盘订单。下一阶段可围绕季度变化与价格确认或年度质量提出有限的新组合，先固定共同范围、缺失处理、对照、成本和风险条件，再计算完整账户收益。前23种组合的结果保持原样。

## 可复核入口

- [输入公式与冻结协议](/Users/chrise/GitHub/Vibe-Trading/agent/research/quarterly_earnings_inputs_20261105_v1/factor_protocol.json)
- [全部逐期输入](/Users/chrise/GitHub/Vibe-Trading/agent/research/quarterly_earnings_inputs_20261105_v1/features.json)
- [独立原始数据复核](/Users/chrise/GitHub/Vibe-Trading/agent/research/quarterly_earnings_inputs_20261105_v1/verification.json)
- [覆盖与相关性](/Users/chrise/GitHub/Vibe-Trading/agent/research/quarterly_earnings_inputs_20261105_v1/diagnostics.json)
- [原始季度覆盖调查](/Users/chrise/GitHub/Vibe-Trading/agent/research/quarterly_earnings_inputs_20261105_v1/readiness_summary_v2.json)
- [来源下载收据](/Users/chrise/GitHub/Vibe-Trading/agent/research/quarterly_earnings_inputs_20261105_v1/references/receipts.json)
- [输入封存](/Users/chrise/GitHub/Vibe-Trading/agent/research/quarterly_earnings_inputs_20261105_v1/input_completion.json)
