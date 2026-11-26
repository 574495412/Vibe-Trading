# 日内分量动量的来源与适配边界

方向来自作者材料与GitHub实现审计，所有候选、符号、组合和账户合同在本批结果前固定于protocol.json。没有根据过去失败的港股财报反应翻转方向。

- [作者会议材料](https://jacobslevycenter.wharton.upenn.edu/wp-content/uploads/2022/09/Bogousslavsky.pdf)：原生read_document完整读取19页，无OCR或跳页。第4页讨论过去6／12个月并跳过最近一个月的日／夜分量信号，下月分位组合；第5页说明CRSP、GFD和成交／报价源。它研究哪种历史分量有预测力，不能与Lou/Polk/Skouras讨论收益在何时发生混作同一问题。本批用252／21交易日、现金多头和本地数据作明确适配，未复现原论文股票总体、日历月断点或多空收益。SSRN全文和期刊正文被403拒绝，不声称完整阅读论文正文。
- [stockviz/blog固定提交](https://github.com/stockviz/blog/tree/3f364caadc3931dc056be77ee49adaf7f06935aa/momentum/intraday-returns)：印度股票研究，使用私有SQL市值／行情、12日历月缓存、前20等权及固定交易费用扣减。代码确实分别按日、夜、总收益排序，但不是本地可直接复跑的港美股数据或现金账。它不跳过最近一个月，其首日收盘到收盘收益也不能自动成为次日开盘进入后的本地持仓利润。保留源码作审计，没有执行、复制引擎、移植数据库连接或采纳展示收益。
- [Overnight_vs_intraday固定提交](https://github.com/brendanhan000/Overnight_vs_intraday/tree/9284efe6d0baea68e9da47fdc37a1bdf00bb0ca9)：有用之处是区分名义开收盘和调整收盘，检验日／夜乘积恒等式，并明确分量收益不等于成本后账户盈利。其缺失开盘归零／滚入隔夜的分解约定适于其特定诊断，本批缺失开盘直接令整个形成窗口UNKNOWN，绝不据此创建可交易开盘或零日收益。

两份GitHub仓库API的license字段均为空，相关目录／根页面未列明许可；不据此把公开源码当作可自由复制代码。只在ignored runtime保留有散列的审计字节；新增原生因子为数学定义的独立短实现，没有远程代码执行或源码拷入产品。

本批定义为过去231个完整开收盘比值的乘积减一、延迟21个交易日。每个交易日的开盘与收盘使用同股数单位，同日单位因子在比值中抵消；不把名义开盘与含现金应收的经济特征收盘混除。总回报动量和低波动分别沿用现有Registry组件。组合通过原生combination，账户通过原生SignalEngine及实际持仓的TopK dropout。所有32个成本／应收情景预先声明，预测失败仍保留解释性账户，不能以选择性省略得出盈利结论。

原始响应、首次网络失败、普通重试取回的作者PDF、read_document结果、源码快照与SHA均在runtime和sources.json；来源取得成功不是策略通过。[官方会议视频目录](https://jacobslevycenter.wharton.upenn.edu/2022-conference-videos/)另指向作者同名YouTube视频ZPSOyTCKmT8，原始HTML已归档，但视频抓取被节流，未读取完整视频或字幕；只使用已读作者材料，不把视频入口当作观看证明。没有使用YouTube／X／抖音未能核验的收益截图替代本地证据。
