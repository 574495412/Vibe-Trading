# Corwin–Schultz月度价差：原生预测检验拒绝

新增1个研究数学定义，完成原生输入、Registry计算和3次真实factor_analysis，覆盖42个月及前后各21个月。输入覆盖与去重通过，但冻结来源方向的预测稳定性失败。新增实际策略账户／bench均为0，隔离SDM因子已disabled；不是新增有效alpha。

| 检验 | IC均值 | IR | IC为正比例 | 期数 |
|---|---:|---:|---:|---:|
| 全窗口 | 0.023394 | 0.1424 | 52.38% | 42 |
| 前半 | 0.008806 | 0.0465 | 42.86% | 21 |
| 后半 | 0.037981 | 0.2750 | 61.90% | 21 |

每期至少465只配对有效股票。全窗口及前半不达标，后半虽均值为正也不通过IR门槛；不截取后半、反转符号、改变窗口／权重／成本挽救。原34.40%年化／19.98%回撤实际账户不变，50%／25%总目标未完成，非独立样本外。

## 来源与本地原生扩展

完整阅读冻结OpenSourceAP/CrossSection@9f053398c4995651d822e90d81526d0644c6f3e5的BidAskSpread.py及Corwin–Schultz SAS估计核心与月度聚合。2次源码GET均200、Git blob SHA逐个匹配；缓存tree、SignalDoc、GPL2复用。源码仅归档阅读，未执行或导入。原1986论文使用Fitch报价，来源自己以高低价估计替代且标为2_fair；原始论文未全文读取，不称完整复现。

新本地原生loader先以先前收盘价作加法隔夜跳空调整，再计算两日beta/gamma/alpha，逐日max(spread,0)后按月平均，保留来源至少12个有限估计的门槛。不是先平均再置零；不是EDGE估计器，也不将估计价差替换实际佣金／滑点。Sign=+1来自来源定义，不是将旧负EDGE失败改方向。

严格公共数据适配不推断CRSP买卖均价标志，不保留旧高低价补坏日；零量、坏区间和缺失对保持未知。要求完整XNYS源月，源月及前一交易日已知非普通事件整月排除。使用既有名义高低收盘价与名义股数成交量，无新行情、财务、分红或公司行动采集。当前文件哈希不认证历史首次可得或事件全集。

独立标量重算428694个有效两日估计，6411个未知；最大绝对差1.28e-15。另核对20426个有效月度估计和364个未知。真实未来OHLC／成交量扰动及历史截断前缀完全一致。199个可比缓存peer未达到平均绝对Pearson>0.99重复门槛；11个覆盖不足跳过，未声称穷尽全Registry。

标签仅复用上一轮已纠正的不含现金分红价格标签。本轮再独立核对全部20314个有效标签与名义收盘价端点，实际19–23交易日，非固定21行。SciPy逐期重算全部三组IC并核对原生分组诊断文件。分组曲线没有完整账户费用和资金会计，不是扣费策略收益。

## 原生注册接口缺口与恢复

初次准备完成输入／Registry／去重后，sdm_register接收decay_horizon=21却仍保存默认20，断言在任何factor_analysis之前中止（实际exit1）。不是仅调用漏参：原生工具schema和execute均不支持该字段，kwargs被静默忽略。已扩展该原生接口，显式整数0–512验证并写入Artifact，省略仍默认20；11项新真实SQLite／无效输入检查及23项既有注册／治理检查共34项通过。

从终止检查点恢复，使用原生store API修正同一个created记录为21，保存前后回执；没有重新生成输入、Registry得分或重新注册。随后3次真实factor_analysis完成并禁用该因子，SQLite稳定快照1个disabled、0条bench。原错误日志、原工具源码、冻结清单及恢复计划均保留。该字段是描述性衰减元数据，不自动改变实际标签、持有周期或换仓频率。

最终输入／因子相关26项检查通过（135条既有时区警告），包括负值逐日截断、隔夜调整、最低观测、事件掩码、坏日不补齐、完整日历、前缀与未来扰动、全core回归。初稿24项和最终26项不能相加。全core现在102个数学定义，其中93个research，不等于102个有效股票alpha。

证据：protocol.json、implementation_freeze.json、pre_analysis_interface_correction.json、runtime/factor_receipts.json、screen_results.json、independent_verification.json、process_receipts.json及evidence_manifest.json。完成目录不可覆盖重跑。未下单、部署、推送或变更运行服务。

来源：[冻结高低价估计源码](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/PrepScripts/corwin_schultz_edit.sas)。
