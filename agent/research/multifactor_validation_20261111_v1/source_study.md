# 强基准、配对统计与港股数据来源

上一轮确认了较强的已观察历史参考。本批沿既定验证计划补齐强 ETF 对照及收益差的不确定性，不修改候选权重、股票池、换仓规则或历史区间，也不把新的原生重放叫独立样本外。

## 原生账户合同

QQQ、MTUM、QUAL/MTUM50/50 的报价、股息和支付合同来自 conservative_native 已封存原生账户，逐个核对配置、桥和输入 SHA-256。与三因子参考核对 USD10,000、2023-04-03至2026-09-30、原42个月末日历、次日开盘、整股、结算现金、佣金、滑点及末日清仓。

旧 ETF 配置没有显式 leverage；GlobalEquityEngine 的有效默认值为1.0，与参考显式1倍一致。准备阶段按这一原生默认值归一后再比较，未因收益更改合同。inputs_v1 的初次检查因此停止，inputs_v2 后补全来源元数据，最终 inputs_v3 用于12个实际账户；前两次准备不计为策略回测。

本轮通过 hypothesis→配置→SignalEngine→backtest→链接→实际 SQLite bench；每个账户后独立重建固定目标、成交、费用、结算和 NAV。三类被动参考不是新因子，不声称进行了额外因子准入。12项账户会计列均与旧原生对照一致，新的 benchmark/active-return 展示列不混称账户收益变化。

## 本地原生配对验证扩展

原 backtest.validation 的 Sharpe bootstrap 使用独立收益抽样；本批需要保留候选和对照的配对、局部时间相关性，因此新增 `backtest.paired_validation.paired_block_bootstrap`，通过 `backtest.validation` 导出供原生输出直接调用。这是本地扩展，不是上游已经认证该策略。

方法参考 [arch 的循环分块文档](https://bashtage.github.io/arch/bootstrap/generated/arch.bootstrap.CircularBlockBootstrap.html)及[区间文档](https://bashtage.github.io/arch/bootstrap/confidence-intervals.html)，读取版本标为8.0.0；本地 NumPy实现没有复制或运行其源码。抽取连续等长块，末尾循环，使用相同索引抽取两个完整收益路径，再计算统计量。

输入是实际原生 NAV 的42个非重叠月度净收益，首月从初始资金测量，包含末日清仓；所有路径精确对齐，不丢缺失值。年化频率为“42／实际日历年数”，使统计点估计严格等于原生日历 CAGR 差。重采样只估计观察到的收益差不确定性，不重新撮合、创建新账户或预测未来可实现收益。

在计算前冻结六个月为主块，三／十二个月作敏感性，100万次、固定种子20261111、95%区间。标准／压力对SPY、QQQ、MTUM、QUAL/MTUM共八项比较；毛额／零应收路径先核对完全相同，统计只计一份。尾部分位按8项做Bonferroni敏感性，80／800项为另外预声明的敏感性，不是估计出的实际独立试验数。每个请求的尾部至少要求25个预期抽样点，避免用不足分辨率的极端分位数伪装精确结果。

循环块和有限历史的平稳性近似不能覆盖未观察的新市场状态。返回的 positive_resample_fraction 是重采样比例，既不是p值，也不是未来盈利概率。100项相关测试覆盖旧验证入口、精确配对、独立标量重算、符号反转对称、缺失拒绝和尾部分辨率。

## 历史搜索没有被完整校正

只读盘点研究目录浅层96个SQLite策略库，找到620条美股策略记录、63种当前信号引擎源码字节。它们包括费用／应收情景、重复方法、不同窗口及代码版本，不是620或63次独立检验；更深目录、未登记试验、其他工作区和源修订也没有全部覆盖。有效独立试验数仍未知，不能把本批八项尾部校正宣称为整个研发过程的选择校正。

## 港交所披露输入探查

阅读 [HKEX官方搜索页](https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=en)与[官方发布说明](https://www.hkex.com.hk/Global/Exchange/FAQ/Getting-Started?sc_lang=en)，并核对其公开JavaScript中的前缀搜索路径。参考 GitHub `skxox/hkex-announcement-sync` 固定提交 `5850743013f66f4532e13856163964dded612545`，MIT。没有执行远程代码或启动其服务，也没有采用其UA／代理轮换等行为。

用固定标识的普通公开HTTP会话，精确匹配00700腾讯的stockId，按网站正常JSF表单提交2026年3月，再分页读取官方JSON。10条页和11条完整页的前缀一致，最终hasNextRow=false、recordCnt=11；11个NEWS_ID唯一，日期均在请求月内且有小时分钟。

其中2025年度业绩公告的公开记录为2026-03-18 16:30香港时间。原始DATE_TIME、证券标识、标题、类别、文件链接及所有原文均保留；时间显式转换为Asia/Hong_Kong和UTC。这里只证明一只股票一个月的元数据合同可观察，未完成十股全历史、身份沿革、取消／重发时钟、价格事件窗口或港股因子回测；`native_hk_event_factor_ready=false`。

不能将网页当前的取消／修订状态当成过去已经知道的状态，也不能从当前搜索结果推断完整历史 API 版本。后续应在原生数据模块保留原始发布与修订时钟、完整分页和缺失记录后，才接入港元基准及事件反应因子。现有港股账户和服务未改动。
