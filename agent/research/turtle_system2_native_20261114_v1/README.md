# Turtle System2：输入完成，资金账户保留UNKNOWN

本轮将已阅读的Turtle System2接入原生SignalEngine、周度N定仓及实际资金单位风控。4次预定原生运行中，两次原基准控制成功且主要财务文件完全一致；两次来源策略因持仓事件与单位状态衔接未完成而失败，实际bench均为0。**Turtle完整窗口CAGR和最大回撤均为null，50%／25%目标未达成。**

## 来源与股票适配

沿用已封存`../turtle_source_native_20261114_v1/`的TradingBlox原始扫描PDF、作者文本镜像、原生文档读取记录及SHA。本轮重读镜像第15至27页的市场、N、单位、周表、4／6／10／12风险限制、年度名义账户、System2入场及止损规则。20日通道退出规则沿用前轮已核对来源。原扫描提取与OCR失败、镜像版式不同且全文等价未认证等限制保留。

原文明确允许全部资金采用System2，所以没有额外加入System1的上次假想赢家跳过机制。本轮冻结：55日高点加固定模型tickUSD0.01入场；20日低点减tick退出；每单位1%名义账户/N；每次按上一笔实际含滑点成交价加半N加仓；初始2N保护，每次真实加仓抬高旧单位止损半N。

这些是明确披露的股票适配，不声称原期货多空收益复现：只做多、固定2022美国495股及原8个执行继承代码、固定2022sector作为close group、全部US股票作为loose group、前收盘55日涨幅排序及ticker并列顺序。周表使用前ISO周最后已完成NYSE交易日的N；年度名义账户使用新年首个执行日前收盘真实NAV，亏损10%分级减名义账户20%，恢复年度起点后复原。低至年度参考一半时名义账户归零是极限处理，不是原文强平规则。

## 原生实现与资金边界

新增原生`src/quantlib/turtle_system2.py`计算完整已完成输入和支持的前收盘计划，配套说明在同目录`.md`。因这是完整规则策略而非新增横截面因子，Registry新增0、factor_analysis调用0、accepted alpha0，不把相同公共状态复制成股票因子。

原生`CashUnitOrders`扩展显式live单位上限、按实际已资助单位绑定的4／6／10／12风控及逐单位精确整数前向split单位重表达。默认旧累计单位上限保留。资金、份额、结算、claim估值、费用和成交仍由原生会计拥有，辅助模块不另算资金账户。显式`adds_then_stops`为日线OHLC模型，不保证最坏或实际tick路径；不支持的持仓行动、个别单位非整数entitlement继续UNKNOWN，不删除股票来绕过。

`protocol.json`先于新特征与结果冻结。`implementation_freeze.json`在真实输入计算前冻结所有实现、信号、原账户及数据；来源策略首次账户运行前另有加法式`execution_freeze_v2.json`。原启动脚本有一处`else`后空格缺失，AST预检发现时尚无任何账户尝试；原脚本和错误记录保留，新`run_native_v2.py`只修正语法并核对加法冻结，未改变信号、参数、输入、成本或窗口。

## 输入与检查

155项账户运行前相关检查通过，其中137项既有现金／单位／day-order／global回归、18项新增来源和单位风控检查。新增覆盖Wilder种子、非普通事件与缺失重置、Good Friday假日周前缀、未来价格扰动、日内split单位换算、名义账户亏损分级、年度恢复、真实成交锚点、实际资金单位限额、live单位再补入和日志压缩不改变成交。之后另做2项隔离的plain/gzip无损writer检查，仅证明文件writer，不称未完成来源账户已写出完整gzip流水。

真实原生输入为1,695个会话×495股；503个执行代码文件OHLCV与原基准逐值完全一致。全特征、前缀重算及未来价格扰动对比每组4,358,970单元一致。没有新行情、分红或公司行动请求。当前缓存及纯split重建仍不能认证历史API首次可得。

`verify_inputs.py`直接从冻结原始panel与nominal parquet独立分段，使用lfilter递推、显式窗口max/min与周度纯单位重绑定核验5,873,175个特征单元、842,234条nominal源记录、542段有效连续区间及352个周表重置。N与weekly N最大误差分别3.13e-13、2.85e-13，通道、强度及scale误差0。初次独立审计遇到Arrow nullable列的object dtype，未产生审计结果；原脚本／日志保留，显式转float后完成，未改原生特征或账户。

## 实际生命周期

每次预定运行实际经过hypothesis → GenerateConfig → Scaffold/SignalEngine → 原生backtest子进程。成功控制再Link，实际读回SQLite initial bench。失败来源保留failed状态和skipped bench，不注册外部收益。

| 预定运行 | 原生状态 | 实际initial bench | 日历净年化 | 最大回撤 |
|---|---|---:|---:|---:|
| baseline_standard | success | 1 | 34.3957% | 19.9772% |
| baseline_stress | success | 1 | 32.8840% | 20.3285% |
| source_standard | failed / UNKNOWN | 0 | null | null |
| source_stress | failed / UNKNOWN | 0 | null | null |

窗口为2023-04-03至2026-09-30，USD10,000、无杠杆整数股现金账户、排除全部现金分红。标准单边佣金0.3%、最低USD1、滑点0.1%；压力全部双倍。两控制的equity、positions、target_positions、fills、trades、cash journal及action journal共每组7份主要文件逐字节等于原基准。账户合同没有换成年频标签、短窗口或其他费率。

## 失败定位与边界

两来源原生失败为`UNKNOWN_NATIVE_UNIT_ACTION_REBASE`，均无资金结果artifact、无完整收益、无bench。第一项额外工程诊断尝试在SignalEngine顶层赋值，被原生source validator拒绝，尚未进入账户引擎；其独立记录同样disabled、bench0。它不是新增来源策略或另一个资金回测成功。

随后辅助诊断直接调用原生runner公开入口、使用原信号和同一财务配置，只移除artifact/bench跟踪身份；没有改动原生执行方法，没有模拟器或绕开source validator。只在真实异常抛出后读取Python traceback。该辅助replay不是官方完整经济账户，也不提供绩效结果。

实际标准成本上下文定位到**2023-10-13 ATVI现金并购**：现金owner已删除原5股持仓并登记已知本金、付款日未知的cash claim，但单位模块仍保留原5股及止损，随后触发不支持行动错误。上下文含99笔实际原生前缀成交，仅用于定位，不计算部分窗口年化或回撤。压力账户有相同异常类别，其具体首次事件未另做上下文认证，不能把标准诊断日期强加给压力路径。

这一缺口需要单位状态与既有原生现金并购owner的custody同步，而不是补采分红或行动数据。后续应保留当前失败版本，在新的冻结版本中验证claim身份、份额及native持仓退役，再以相同完整合同重跑。其他个别单位非整数split或未支持行动仍须如实保留UNKNOWN；不能凭修复这一处就称完整策略已通过。

独立`verify_lifecycle.py`核验4次预定状态、实际2条initial bench、全部5个隔离artifact均disabled、来源两次CAGR/DD空值及标准异常的真实单位／持仓不一致。保留全部旧失败与启动／诊断错误，不执行订单、部署或运行服务变更。证据见`independent_*verification.json`、`runtime/accounts.json`、真实各运行目录、`native_debug_result.json`、`seal.json`。
