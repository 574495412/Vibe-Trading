# 原生现金日订单：接口验证完成

这是本地原生执行扩展的技术验证，不是新策略收益。接口、费用、现金、身份和时序由`BaseEngine`／`GlobalEquityEngine`／USCashAccountMixin拥有，完整合同见[原生文档](../../backtest/engines/cash_day_orders.md)。

75项检查：20新增日订单、3MRL规则、52旧回归。首轮4失败／68通过日志保留：充分现金却误用了总篮子浮点缩放造成少一股、callback副本会污染校验上下文、以及测试需接受先行的原生持仓缺价拒绝；修正在任何MRL完整账户结果前完成。最终实现保留充分现金的完整整数意图、独立的权威校验快照与既有缺价guard。

两个合成报价技术账户真实走hypothesis→config→scaffold→SignalEngine→backtest子进程→link→SQLiteinitialbench，分别标准和双倍成本。实际各4笔原生fill，限价成本、止损跳空、资金不足未成交／日单撤销、卖款锁定和第4日收盘均核对。两个真实技术bench独立存储且已禁用；合成报价没有经济alpha意义，不算MRL历史成功账户。

四个完整历史月度控制在新接口关闭时，完整净值／持仓／目标精确复现原冻结路径。MRL本身的两个成本账户因PARA2025-08-07选择权合并事件失败、无完整NAV及bench，完整源收益仍UNKNOWN；接口有效不修复事件权益数据，也不使50%／25%目标达成。

[技术回测](native_fixture_results.json) · [最终核对](final_native_verification.json) · [75项测试](tests.log) · [原生MRL尝试](../bensdorp_mrl_native_20261113_v1/README.md) · [证据清单](evidence_manifest.json)
