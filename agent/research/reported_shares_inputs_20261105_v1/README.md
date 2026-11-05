# 估值输入：历史披露股数与现金流收益率

已实现两个估值输入：经营现金流收益率OCFY，以及扣除现金资本开支后的现金流收益率FCFY。分母使用最近已披露股数按已知整数拆股滚动后乘以当期名义收盘价，是**市值代理**，不是准确的当期流通市值。尚未计算新组合收益，未新增策略准入或模拟账户。

固定2022年末500个历史发行人，45个决策期，保留22,500个公司月份的完整分母。OCFY可计算19,379个（86.13%）；FCFY可计算12,842个（57.08%）；市值代理可计算20,494个（91.08%）。其余记录保持未知，未用平均稀释股数或零资本开支替代。

经营现金流相对价格的便宜程度与原盈利质量有所区别。在五项输入共同可用且每行业至少10家的较窄范围内，OCFY与Q的行业排名相关性中位数为-0.207，与12个月动量为-0.270；OCFY与FCFY为0.814。低相关仅支持进一步提出互补假设，不证明有超额收益。这个共同范围每期222—248家公司，不能与OCFY单独覆盖率混为一谈。

## 数据含义和重要限制

只使用最近季度或年度报告的`dei:EntityCommonStockSharesOutstanding`，关联原始申报受理时间并延迟一小时；该报告缺失时不回退更早股数。要求股数观察日在报告期末与提交日之间、至决策日不超过183天。保留重复一致记录，冲突、过期和多股类口径未解决时记未知。后续未披露回购或增发仍无法准确恢复。

SEC的API收录标准分类、适用于整个申报实体的事实，不能把缺失的股类维度事实当成没有其他股份。[SEC接口说明](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)

复查488份留存原始年度封面，其中457份有公司整体股数匹配，共485个事实与API完全一致；另有121个带维度事实，2个子公司英文数字转换未解析，均未混入整体股数。这不是对所有7,858份逐期选中报告的原文认证。原始数据来自当前捕获版本，历史披露时点可核对，但不是历史API快照。

SIVB反例保留：2023-07-31，旧年度经营现金流28.64亿美元除以0.29美元报价对应的市值代理，得到166.82倍。这不是投资收益。其[2023年3月17日8-K](https://www.sec.gov/Archives/edgar/data/719739/000119312523073665/d485308d8k.htm)已披露3月10日停牌和3月28日暂停纳斯达克交易。不能因包中继续有报价就假定普通交易所账户可以买卖；未来候选必须加入已知交易限制。旧持仓在停牌后如何标记和回收需要单独模型，不能回溯删除停牌前历史，也不能把后来旧股取消日期提前到银行倒闭日。

部分多股类大公司没有可用的整体DEI股数；已知市值代理内部的前十权重不能称为标普500集中度。FCFY的资本开支缺失尤其影响地产、能源等行业，所以当前不把它作为下一批共同输入的硬性要求。

## 方法来源

按用户偏好直接从GitHub固定提交`9f053398c4995651d822e90d81526d0644c6f3e5`下载OpenSourceAP的cfp、CF、BM源码供阅读；保存文件和哈希，未执行或复制外部实现。

`cfp`在直接经营现金流可得时使用经营现金流/发行人市值；本地OCFY借鉴这一分支，缺失时不使用其应计推导回填，分母也明确降格为披露股数市值代理。`CF`实际是利润加折旧，`BM`使用有形账面权益及财政年末市值，不能用当前字段冒称精确复现。FCFY另扣同份年报披露的现金PPandE资本开支，属于明确记录的扩展。

## 核验与后续

独立计算验证22,410个已关联发行人股数状态、20,494个市值代理及44,820个收益率值或未知状态。7项时点与拆股测试、3项原始封面解析测试通过。两个独立验证器实现问题及修复前代码/日志均保留；冻结的输入规则和构建结果未改写。

下一批研究可在清楚的普通交易所账户限制下测试经营现金流估值与质量、价格确认的互补性，同时保留纯估值、纯质量、纯动量、相同可用范围等权/市值代理权重及SPY对照。候选、规则和数量必须先冻结，不能依据新收益再选择。本批只是支持该方向的数据与源码进展，经济目标尚未达到。

- [输入协议](/Users/chrise/GitHub/Vibe-Trading/agent/research/reported_shares_inputs_20261105_v1/protocol.json)
- [逐期输入](/Users/chrise/GitHub/Vibe-Trading/agent/research/reported_shares_inputs_20261105_v1/features.json)
- [覆盖、行业与相关性诊断](/Users/chrise/GitHub/Vibe-Trading/agent/research/reported_shares_inputs_20261105_v1/diagnostics.json)
- [独立算术验证](/Users/chrise/GitHub/Vibe-Trading/agent/research/reported_shares_inputs_20261105_v1/verification.json)
- [重大数据质量问题及原文绑定](/Users/chrise/GitHub/Vibe-Trading/agent/research/reported_shares_inputs_20261105_v1/material_quality_findings.json)
- [原始封面核对](/Users/chrise/GitHub/Vibe-Trading/agent/research/reported_shares_inputs_20261105_v1/original_cover_check.json)
- [实现问题及测试记录](/Users/chrise/GitHub/Vibe-Trading/agent/research/reported_shares_inputs_20261105_v1/implementation_notes.json)
