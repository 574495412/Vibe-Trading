# Turtle System 1 来源准入：日 OHLC 无法唯一确定原文状态

本轮只固定原始来源、读取当前官方实现文档并验证三个合成反例。
`protocol.json`先于本轮来源抓取和合成诊断冻结，不生成真实股票特征，
不添加财务 owner，不启动hypothesis/config/SignalEngine/backtest或写入bench。
实际账户与initial bench均为0，CAGR和最大回撤均为null，50%／25%总目标未完成。

## 原始规则与既有边界

[原始规则目录](https://tradingblox.com/originalturtles/originalturtlerules.htm)及其
[PDF](https://tradingblox.com/originalturtles/originalturtlerules.pdf)来自原始Turtles发布站。
引用既有`../turtle_source_native_20261114_v1/references/OriginalTurtleRules.pdf`，
17,272,025bytes，SHA256
`cfd448f2061379b7813eecec7d1a12d9ab6fbd9eaa396a771da4db0b7be593d4`。
本轮核验旧文件SHA，不复制17MB，也不重新请求PDF。原PDF第13张（index12、印刷p19）
已直接看图核对；旧文本镜像版页码不同，不能混用。

经典System1采用前20日高低点外一个tick入场。上一笔该市场的突破包括实际未参与的
假想交易，多空共用前笔结果；假想short亏损也能放行下一笔long。逆行2N先于盈利的
10日退出则判失败；前笔赢家跳过普通20日突破，但55日保险突破避免错过大趋势。
System1章节的退出是10日反向突破，未给保险入场改用System2的20日退出例外。
初始2N保护、实际成交价起算半N加仓及最多4单位属于完整规则，不能只换20／10窗口。

旧`TurtleSystem2Policy`及其protocol明确未实施上述假想赢家过滤。本机制仍属于同一
Turtle家族，不是独立策略家族，更不使旧失败变成成功。既有
`turtle_quote_reference_native_20261114_v3/protocol.json`的
`source_case_target_eligible=false`保留；其标准来源账户失败、压力UNKNOWN及原市场／tick
限制不变。本轮不重复或修复System2。

## 当前官方实现文档不是原文的唯一解释

[Trading Blox官方Turtle文档](https://tradingblox.com/docs/users-guide/17-built-in-systems-and-blox/turtle-system-rules/)
原HTML保存于`references/current_turtle_system_rules.html`，实际GET200、大小与SHA见
`source_receipt.json`。精确连续HTML片段逐一经过原生`DocReaderTool.read_document`，
每段非截断，回读可逐字符重组原始HTML，证明完整读取而非只登记来源。
完整main元素派生文本与原始SHA绑定；没有执行其中的Blox代码。

现行默认并非经典参数：entry18、exit8、entry offset−0.4ATR、stop1.8ATR、最多1单位；
`Trade If Last Is Winner=TRUE`意味着赢家也交易，即跳过过滤关闭。
不能直接采用这些默认值而称经典20／10／2N／4单位复现。

文档说明称过滤仅看regular突破、不看failsafe；公开`Entry Order Filled`代码却在实际
首单位成交时重设虚拟position、entry和stop，没有排除failsafe。此处是实质说明／代码
冲突，不以其中一个默默填补另一个。

公开`After Instrument Day`代码先以收盘价盯市虚拟盈亏，再依次检查long突破、short突破、
long退出、short退出；同方向已有虚拟仓不重开，反方向可能覆盖。新虚拟止损使用当前
daily ATR；假想盈亏为价格差，不扣佣金滑点；这些是此当前实现的选择。
原文没有给出这个日bar状态机，也没有把真实盘中顺序授权替换为代码顺序。
本轮保存的是当前HTML的SHA固定版本，不声称存在可核对的Git提交。
原文免费公开不等于MIT／Apache许可；未核实这份文档代码的开源授权，不将其vendor到
生产或研究owner。HTML只作只读来源档案，后续如实施须独立编写方法并保留差异。

## 三个实际运行的合成非唯一性检查

`synthetic_counterexamples.json`保留所有整数OHLC、明确分段线性路径、精确有理数触及时刻
和真实断言结果，不生成NAV或外部资金账户。

1. O100/H112/L88/C100，20日上下触发为110／90。先高后低与先低后高是同一OHLC的两条
   合法路径，首个假想突破方向相反。没有伪称这个检查确定完整System1最终状态。
2. O105/H112/L99/C111，long触发110、N5、初始2N保护100。低点在入场之前的路径与
   低点在入场之后的路径，使第一笔假想交易是否当日止损不同。后续是否同日重入仍未规定，
   不用一个隐含重入规则掩盖此差异。
3. 若前史结果仍是{winner,loser}，后续O105/H112/L104/C111、U20=110、U55=120，
   loser分支触发而winner分支不触发。这是前史不确定性的条件传播检查，不声称第二例
   单独已产生完整盈利的另一笔交易，也不把默认loser当成真实状态。

合计3个合成检查、4条明确盘中路径和2个历史门控分支，均实际通过。
两条常见极值路径一致也不证明穷尽盘中反复触碰；本轮没有作这种认证。
反之，已有long的盈利10日退出价在entry之上，而2N保护在entry之下，若开盘在盈利
退出价之上且价格连续，则嵌套价位已可确定盈利退出先触及。不能把所有同bar触及2N和
10日退出的情况都标UNKNOWN；跳空还须核对开盘可得价和明确执行合同。

## 未通过的准入与下一步边界

原文仍缺假想交易的N版本、保本及费用口径、初始状态、重复突破、未平仓时的处理和
OHLC内顺序。完整双向OHLC、因果连续价格、已知事件边界、XNYS日历和明确历史tick合同
是后续必要输入，但不能补回盘中顺序。只做多的真实账户仍须跟踪假想short。

因此`source_exact_daily_OHLC_implementation_admitted=false`。可另行冻结一个明确的本地
日bar解释，或先补足需要的输入合同；本轮没有选择这样的解释，也没有潜藏默认现金、
默认输家、默认路径或事后A/B救援。下一轮如有真实策略收益，仍须原生完整链、同US495／
USD10000／877日／整数股现金／原费用和双倍压力合同；本轮来源验证不能替代收益证据。

实际退出码和来源／DocReader计数见`actual_exit_receipt.json`、`results.json`与`seal.json`；
新目录内容由`evidence_manifest.json`封存，冻结旧owner和旧证据的SHA逐项复核未变。
没有新行情、事件、订单、部署或服务变更。
