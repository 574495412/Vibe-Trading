# 普通股权益输入补齐：债务发行候选仍缺少足够共同样本

关键发现：已缓存官方SEC字段定义将CommonStockholdersEquity标为2013-01-31停用。
七个发行人历史曾出现该字面标签，不等于当前年度覆盖。当前42个月末没有可用的字面普通股权益值。
本轮根据已读取字段定义实现一条明确的本地受限会计恒等式；没有简单把总权益替代普通股权益。

## 原生数据合同

新backtest.loaders.sec_common_equity优先接受同年度申报的字面普通股权益；
另一路仅在同accession/form/filed、同财政年末明确披露PreferredStockSharesIssued=0、
PreferredStockValue=0时，接受StockholdersEquity作为无已发行优先股条件下的普通股永久权益。
官方定义说明StockholdersEquity归属于母公司、排除少数股东和临时权益；
Issued包含已回购的库存优先股，Outstanding=0不能替代Issued=0；Value是面值／法定价值，不能在非零时直接当账面值扣减。
若有额外已知未偿股数或清算优先权披露，必须为有效零；缺失额外字段不被写成零。
字面值与恒等式冲突保持UNKNOWN；最新缺字段不退回旧申报，不用含少数股东总权益，负普通股权益保留为已知负值。

选择由既有原生annual_operating_inputs索引校验原始申报元数据，按最新财政年／最新已知版本，
仅10-K/10-K/A，接受时间+1小时、最大可用年龄550天。资产负债表点值只需准确年末，不用收入流起点代替年末语义。
所有字段须为精确单位USD或shares、同一原始filed日期、无冲突的有限值。
这是本地条件式输入身份，不是原始Compustat CEQ或CompanyFacts历史首次可见版本认证。

另新增原生sec_debt_issuance，仅准入ProceedsFromIssuanceOfLongTermDebt的同申报、
同年末、330–400天USD总发行额。净债务、其他资本证券、季度流量或缺失零均不替代。

## 实际重建与独立核验

501份缓存字段库存完成，52项原生输入测试通过。重建原495股／42个月末的20,790个状态。
普通股权益已知5,709格，其中负值489格；全部来自明确零优先股条件路径。
年度长期债务总发行额已知9,040格。没有新增SEC财务、行情、分红或公司行动请求。
独立从原始metadata与CompanyFacts重选全部20,790个状态、55,305条原始行，值与状态逐格一致。
495个发行人实际截断／扰动检查通过；其中484个确有22,140条未来字段，未影响过去结果。

## 债务发行仍未准入

与原资格、已有市值代理及下一实际月末价格标签相交后，共同样本每月40–50股；
已知零发行组4–21股，正发行组27–41股。未达到事前冻结的每期50股、各离散组至少5股门槛。
因此没有生成Registry股票分数、没有factor_analysis、没有SDM资金回测或bench，CAGR／最大回撤均为null。
这是数据共同覆盖不足，不是零收益，也不是已经证伪债务发行效应。原先UNKNOWN记录保持。
没有删除不足月份、放宽零值规则、替换净债务或降低门槛。
后续若该候选准入，已固定采用原生group_values=[-1,0]的两离散组，而不是把二值信号任意切成五组。

原34.40%年化／19.98%回撤基准14份资金文件SHA未变；50%／25%总目标仍未完成。
没有订单、部署或运行服务修改。

证据：[定义库存](inventory.json)、[原生定义读取](native_definition_readback.json)、
[冻结规则](admission_protocol.json)、[输入](input_verification.json)、
[独立核验](independent_verification.json)、[结果](results.json)、[测试](test_receipt.json)。
