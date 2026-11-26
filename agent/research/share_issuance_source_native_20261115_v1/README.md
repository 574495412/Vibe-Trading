# 一年股份净发行：原生预测门槛未通过

本轮完成新的SEC披露股数输入适配、Registry计算及6次真实factor_analysis（原始因子／同覆盖基准，各完整与前后半段）。因子方向为正，但强度不足，未进入组合或资金账户。没有新增资金收益、账户bench或有效alpha；50%年化／25%回撤目标仍未完成。

| 样本 | IC均值 | IR | 正IC比例 |
|---|---:|---:|---:|
| 完整42月 | 0.022036 | 0.2817 | 64.29% |
| 前21月 | 0.018343 | 0.2060 | 61.90% |
| 后21月 | 0.025729 | 0.3797 | 66.67% |

冻结门槛为IC>0.03、IR>0.5、正IC比例>55%，三个时间切片均须通过。正IC比例通过，但全期及两段IC／IR未通过。每期425–450只可比较股票，覆盖达标；不能因为方向为正就跳过冻结准入门槛。保留失败，不改符号、6／18月滞后、字段、权重、观察窗或费用挽救。

## 固定来源及差异

原样阅读OpenSourceAP/CrossSection@9f053398c4995651d822e90d81526d0644c6f3e5的ShareIss1Y、NetEquityFinance、ShareRepurchase三份完整Python核，3次HTTP均200并匹配既有固定完整树GitblobSHA1，复用SignalDoc及GPL2许可证。未复制／导入／执行外部代码，原论文全文未读，不声称精确论文复现。

ShareIss1Y代码先算shrout*cfacshr，再以6与18个日历月端点算百分比变化；元数据却写shrout/cfacshr。跟随代码数学与原负方向，不改成对数差、12／24月均值或压缩有效行后的滞后。这里的“一年”指两个端点相隔12个月，另有6个月滞后，不是24个月持仓。

CRSP当期股数及调整因子没有以其他提供者字段冒充。本地明确适配为原SECDEI整体已披露点股数：最近已知报告先选，接受时间+1h；该报告缺少／冲突／过期股数则保持未知，不能回退旧报告，不能替换加权平均／稀释／流通股数。要求同accession、form、filed_date、正整数shares单位，观察日期在报告期末与提交日之间且不超过183天。两个历史端点均按当时XNYS月末close+5min判断可用。

任何已知单位事件跨过这对原观察日至较新端点，比较均UNKNOWN，不估计cfacshr或猜测拆股后发行数量。它只能提供有条件的同单位检查，不认证完整行动覆盖、历史API版本或精确当月发行数。所有原495个目标股票／未知状态均保留，没有以删股获得更好结果。

## 输入与源码核对的实际收获

复用并核对1231份既有companyfacts／申报元数据文件及495份旧股数状态文件，没有新SEC、行情、分红或行动请求。通过新原生selector重新计算81个月×495股的40,095次选择；37,148个可用状态逐项匹配旧值、来源及可用时钟，2935个双方未知，另12个旧可用记录因更严格filed_date绑定而转UNKNOWN。原始差异保留在strict_filing_binding_rejections.json；这表示来源日期不一致，不擅自裁定哪一方日期错误。

原生端点层构成6／18月比较，42个原决策共18,509个有限因子值。独立Decimal算术核对全部20,790个目标状态，最大有限公式误差1.11e-16；旧选择若未知绝不被新选择放宽。真实修改9477个未来已披露股数状态、截断未来状态与单位事件后，59400个原生历史端点单元精确不变。该验证不认证未观察事件或全部可能输入。

NetEquityFinance代码实际为(sstk-prstkc-dv)/平均资产，元数据遗漏dv。它需要不同的完整融资／股息字段合同，本轮未准入，不把缺失股息记0，也不为它追加采集。ShareRepurchase源码是实际现金流回购指示，不能冒充此前公告的回购意向；这里只作规则区分，没有伪装成第二个已测试因子。

## 去重、标签与原生归属

旧ConservativeFormulaNPY24m也使用股数，不能称为全新独立信息。按原单一股票CIK映射比较，其平均绝对Pearson为0.3508。限定缓存共有195个有效比较、13个支持不足／缺失项，没有>.99重复；这不是全Registry覆盖或独立alpha证明。

使用已更正、排除全部现金分红的下一实际月末名义价格标签，20,314个有限值独立匹配股价端点。源码元数据的12个月组合期与这里下一月标签不同；本结果只拒绝本地月度兼容假设，不反证原始12个月多空策略。月度特征与标签存在重叠，不能把42次IC当成42个独立年度实验。

6次真实FactorAnalysisTool输出的168个IC、840个分组NAV单元独立重算，使用工具实际默认CSV解析，最大误差5.55e-17／6.66e-16。分组产品不含真实资金、费用及交收，不能冒充扣费组合收益。

25项最终相关检查通过，含16个新时钟／最新报告失效／单位／精确滞后／源缺失／未来前缀案例及9个既有全库检查；先前23项包含在最终25项内，不相加。原生计算归属sec_share_issuance→Registry→实际factor_analysis，1个隔离SDM研究记录disabled，SQLite初始bench为0，稳定备份已保存。

本地0.1.18加研究扩展，HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64。core104=3upstream+95research+6validatedcrypto，是数学定义库存，不是104个有效股票alpha。历史股票池与窗口已反复研究，不是独立样本外。原34.40%／19.98%及压力32.88%／20.33%基准的14个主要财务文件与原封存SHA逐字节不变；未认证原可变数据库的历史保管缺口。

没有新增资金账户、bench、纸面／实盘认证、下单、部署、提交推送或运行服务变更。

[冻结协议](protocol.json) · [预测结果](screen_results.json) · [输入准入](runtime/input_admission.json) · [独立核对](independent_verification.json) · [真实FA回执](runtime/factor_receipts.json) · [去重](runtime/deduplication.json) · [检查](tests_final.log) · [来源核对](source_review.json) · [证据清单](evidence_manifest.json)

来源：[固定ShareIss1Y核](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/ShareIss1Y.py)、[固定NetEquityFinance核](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/NetEquityFinance.py)。来源数学不认证本地投资收益。
