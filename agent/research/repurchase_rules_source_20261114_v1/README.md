# 回购信号的来源规则与输入缺口

已固定`QuantConnect/Documentation`版本`22c9609c95843e716471c5bd5c129c69a483e281`，保存仓库、提交、完整树及三份原始文件的6次成功原生HTTP回执／SHA256。根LICENSE为Apache-2.0；这不提供SmartInsider数据访问或数据许可。未执行LEAN或示例算法。

已读完整Corporate Buybacks示例文件，以及Alternative Data Universes的Share Buyback Universe完整例3；不声称阅读整个仓库。原始源码和许可在`references/`，三份Python代码只作AST语法解析，不等于引擎运行。一次系统Python缺bs4的阅读错误保留在`reader_runtime_note.json`，随后使用项目已有虚拟环境读取，无安装或规则修改。

来源一：[固定版本的Corporate Buybacks示例](https://github.com/QuantConnect/Documentation/blob/22c9609c95843e716471c5bd5c129c69a483e281/03%20Writing%20Algorithms/14%20Datasets/26%20Smart%20Insider/01%20Corporate%20Buybacks/98%20Example%20Applications.html)。经典示例仅交易AAPL，收到意向或交易通知后持仓，满3个**日历日**后在可处理事件时退出；新通知会先刷新时钟。Framework示例同为3日历日期限。不能改称3个交易日、月度因子或已验证回购收益。其资金／短窗口与本项目完整账户合同不同。

来源二：[固定版本的Share Buyback Universe示例](https://github.com/QuantConnect/Documentation/blob/22c9609c95843e716471c5bd5c129c69a483e281/03%20Writing%20Algorithms/12%20Universes/03%20Equity/07%20Alternative%20Data%20Universes/99%20Examples.html)。周初按`AmountValue>10,000,000`筛选，以金额占比加权，SPY开盘后1分钟调仓，退出股票池时卖出。没有把AmountValue擅自解释为本地原始授权上限、增量额度或统一美元值。

`rules_audit.json`核对当前本地286份最终审核：253条当次授权披露、AAPL候选0条、认证完成交易0条、供应商金额字段0条、SmartInsider数据行0条。零条AAPL记录不是AAPL没有回购，也不是策略零收益。经典和周频示例的原样复现均缺输入；本次不能记作失败回测或成功策略。

下一步应明确标注为SEC公告意向适配，先固定事件身份、可得时钟、缺失处理及日历期限，再经原生Registry／factor_analysis、支持的SignalEngine／hypothesis/config/backtest／实际bench评价。原有368条来源缺失和人工2026审核时间限制保留，不把未知填成无新闻、不把旧计划更新冒充交易执行。日历期限、前瞻标签、调仓频率和实际成交持有期分别定义。

本次新增因子、factor_analysis、账户、bench均为0。没有改变原完整账户资金、窗口、成本、分红排除口径，没有订单、部署或服务修改；50%年化／25%回撤目标仍未达成。
