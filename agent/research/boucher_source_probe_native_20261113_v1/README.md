# 其他成熟源策略的适配核对

固定TuringTrader提交`ee138f80bb9d4658fe3ebf03db9fb100e3f70a50`，抓取Boucher_HedgeFundEdge、TradingMarkets_Quantamentals及COPYING.txt；三份原文均HTTP200，Git blob SHA1与原固定完整树一致。只读检查，未执行下载C#，没有本地资金模拟或账户回测。

Boucher文件是Heine债券模型与Bond-Bill-Utility，不是个股突破策略：债券价格、长期及短期利率、公用事业指数和商品／PPI信号，按周在债券与BIL间切换。源代码自述债券指数和交易资产解释不确定，并以PPIACO替代CRB。若用于未来宏观状态，必须补历史版本／发布滞后，不能把今天的FRED序列当过去已知，或暗中换成股票池以称原策略收益。

TradingMarkets文件为三对债券ETF的21／63／126日相对动量多数票、每月二选一，三袖约等权：SHY/BIL、IEF/TIP、HYG/TLT。它不满足当前固定US495个股账户的同池条件。没有因该适配限制宣称策略经济失败，也未用跨资产收益与原股票基准直接排名。

另检查了作者[Darvas案例](https://www.financialwisdomtv.com/post/darvas-box-strategy-backtest-five-years-of-results)：其Quality/Growth历史评分未在文章公开实现，且基础暴露约120%，不能直接等同当前无杠杆股票账户。[Leftyx源码项目README](https://github.com/Leftyx/FinanceBacktestingSharp)是单股、一次一仓回测，并声明未实现IBD RS70；本次只读README，没有认证完整代码或跨股票资金组合，未选作成熟组合基准。

这些是来源及适配结论，0个新Registry定义、factor_analysis、账户或bench。未改动已封存失败、费用、杠杆、股票池、收益口径或服务。来源身份、原始字节及请求回执见[source_receipts.json](source_receipts.json)。
