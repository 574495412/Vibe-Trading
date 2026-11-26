# Anticor v1：原生数值失败，完整收益 UNKNOWN

四次真实原生尝试中，两个原基准账户完整复现，两个 Anticor 账户因 `UNKNOWN_ANTICOR_NEGATIVE_TERMINAL_WEIGHT` 停止。
Anticor完整年化和回撤均为null，实际bench为0；没有经济成功或策略亏损结论。

| 账户 | 扣费日历年化 | 最大回撤 | 实际bench |
|---|---:|---:|---:|
| 原基准标准成本 | 34.40% | 19.98% | 1 |
| 原基准双倍成本 | 32.88% | 20.33% | 1 |
| Anticor标准成本 | UNKNOWN | UNKNOWN | 0 |
| Anticor双倍成本 | UNKNOWN | UNKNOWN | 0 |

固定Git Python30的 `b + incoming - outgoing` 浮点运算会产生极小负权重；预先冻结的严格末值守卫拒绝继续。
原生工具receipt保留完整stderr和skipped bench，失败账户没有equity.csv。所有四个研究artifact已禁用，两个Anticor hypothesis维持testing并附UNKNOWN说明；两个基准hypothesis仅因50/25目标不满足而拒绝，原基准仍保留。

76项实际测试、3处时钟的9次数学调用及119项独立预审曾通过。实际终审83checks无失败，但因没有完整Anticor账户，状态明确为incomplete_native_UNKNOWN、实际trace比较0，不能冒称84次账户审计。
独立现金审计实际exit0：两个完整基准1754行NAV／现金记录和625笔成交通过；另两次失败维持UNKNOWN、0bench。
原14份财务文件与冻结owners/输入全部SHA一致；已备份实际SQLite，合计2条bench。

后续另冻 [v2稳定算术修复](../anticor_allocation_native_20261118_v2/protocol.json)：数学上有outgoing claims的donor会转出全部原权重，以“无转出者留存＋收到的转入”避免相消。
这属于相同规则的数值表示修复，保持窗口、价格、时钟、费用、预算、股票池、缺失规则、调仓和claims方向，不裁剪或归一化，不算新的独立alpha。v1所有失败与原owner保留，v2收益必须由新的原生账户证明。

来源固定Marigold/universal-portfolios提交00af0d4ce30c184a212203c3dcb2cb76a820f925；Git ratio/current-i-old-j/no-drift规则与论文不同。完整60行守卫、月度Top10各次重播均明示为本地适配。反复历史窗口不是独立样本外。
没有新增行情、SEC、新闻、分红或公司行动采集，没有订单或服务变更。

实际证据：native_results.json、native_verification.json、independent_source_audit.json、independent_cash_audit.json、hypothesis_closure_receipts.json、strategy_store_closed.sqlite及各实际subprocess receipt。
