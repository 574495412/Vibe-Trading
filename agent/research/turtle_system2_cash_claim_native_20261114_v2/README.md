# Turtle System2现金并购单位衔接：修复验证，来源收益仍UNKNOWN

本轮把既有原生现金并购权益与逐单位状态接通。六次预定原生运行中，两组合成工程账户、两组原基准账户成功并各有实际initial bench；两组System2来源账户仍失败，完整窗口CAGR和最大回撤均为null。现金并购处理得到真实原生验证，不等于来源策略获利；年化至少50%／最大回撤不超过25%的总目标仍未完成。

## 本次唯一财务状态扩展

新增显式开关`us_cash_unit_known_cash_merger_retirement`，默认关闭。现金账户已将股票转为已知、尚未收款的现金并购权益后，单位模块只有在原持仓已不存在、当前session原生action record唯一、entitlement ID已登记、原生claim与不可动用receivable唯一匹配、整数单位总量等于held_size及parent_quantity时，才能退役旧单位并取消旧campaign意图。实际claim还必须是USD、未验证收款、付款日未知、spendable_cash为0，且原生action内嵌权益等于真实claim。

单位模块不重新计算或增加本金，不生成卖出、费用、成交、已实现利润或获胜交易，也不释放未收款资金。全部钱、claim估值与可用现金继续归原生`USCashAccountMixin`及`known_cash_merger`所有；退役只是单位custody同步。冲突、重复、不完整证明或其他行动仍为UNKNOWN。详见原生`cash_unit_cash_merger.md`。

`protocol.json`在实现和新账户结果前冻结；`implementation_freeze.json`在新六次账户前固定代码、来源脚本、已封存v1、输入与配置。System2信号文件逐字节沿用v1，source配置仅增加该custody开关及独立artifact ID。55／20日通道、周度N、实际成交半N加仓、2N保护、4／6／10／12单位限额、排名、股票池、窗口和费用均未修改，没有根据结果救参数。

没有补采行情、分红或公司行动数据，没有订单、部署或运行服务变更。参考规则网页的两次HTTP请求是后续报价合约学习，不是新经济输入。

## 必须保留的检查时序错误

本轮检查启动处理存在实际错误，不能称“所有检查在账户前通过”：第一版测试为205通过／1失败，补充配置时又遗漏结算日历，随后为204通过／2失败。我漏看这两个失败并提前启动六次运行，还生成了错误的206通过receipt。原日志、错误receipt与当时脚本均保留，并已向用户说明。

失败的两例是严格开关配置测试夹具缺少既有必需结算日历，因而在更早的构造校验退出，未进入目标开关检查。没有放宽原生守卫。运行期间先在独立副本补全夹具，206项全部通过；全部六次运行终止后，再将同一修正应用到正式测试并重跑，仍206通过、0失败。19项新增单位claim检查、187项既有检查的结果见`tests_final_corrected.log`。

从启动到六次运行结束，冻结原生财务代码、来源信号与输入没有变。唯一后续owner差异为测试夹具，旧、新SHA及准确时序在`validation_amendment.json`。原`tests_final.log`仍保留2失败；`test_receipt_initial_incorrect.json`保留错误receipt，当前`test_receipt.json`纠正了事实。这个过程错误不能被成功回测或最终绿灯追溯抹掉。

最后通过`run_required_checks.py`重新执行同一206个用例，以真实退出码、JUnit XML计数和代码SHA生成`post_validation_receipt.json`，不再手工声称测试通过。它明确标记为事后验证，不追溯冒充账户启动前批准；重复运行不增加独立测试用例数量，也不启动新账户。

## 实际原生生命周期

六次均实际经历hypothesis → GenerateConfig → Scaffold/SignalEngine → 原生backtest子进程。成功账户再Link并读回真实SQLite initial bench；失败账户bench为skipped且表中0行。六个独立artifact全部disabled。

| 运行 | 用途与状态 | 实际initial bench | 完整策略收益 |
|---|---|---:|---|
| technical_standard | 合成单位、并购、资金锁定；success | 1 | 不作为alpha收益 |
| technical_stress | 同一合成输入、成本全双倍；success | 1 | 不作为alpha收益 |
| baseline_standard | 原完整账户；success | 1 | 34.3957%年化／19.9772%回撤 |
| baseline_stress | 原完整账户；success | 1 | 32.8840%年化／20.3285%回撤 |
| source_standard | 来源策略；failed | 0 | UNKNOWN／null |
| source_stress | 来源策略；failed | 0 | UNKNOWN／null |

原真实股票合同不变：2023-04-03至2026-09-30、USD10,000、固定2022美国495股及原8个执行继承代码、无杠杆整数股现金账户、排除全部现金分红。标准单边佣金0.3%、最低USD1、滑点0.1%；压力全部双倍。两基准的equity、positions、target_positions、fills、trades、cash journal与action journal各7个主要文件，逐字节等于前轮完整账户。

两个工程账户使用明确合成的报价及日历，不能证明真实交易所／券商日历或现场成交。每例实际有4笔成交：原股票两笔单位买入、另一股票买入与终端卖出；并购时8股转成USD508本金，单位退役没有伪造股票卖出。即使本金存在，另一股票仍只能用原剩余现金买23股，不能靠尚未收款的USD508增加购买力。

## 独立对账

`verify.py`不生成主资金回测。直接读取原生成交、action、claim、receivable、现金、净值、状态及SQLite，核对20个工程资金快照、20个实际NAV点、8笔成交、4个退役单位，最大现金误差1.14e-13USD、NAV误差2.28e-13USD以内。入场锚点、不利滑点、每笔费用、整股最高可负担数量和未知付款本金锁定均独立核对。

原生cash journal在终端清仓前记录，最终NAV包括终端成交及费用；审计按两者真实时序分别核验，未把终端前现金快照误当最终净值。末笔卖出所得仍有独立结算receivable。

审计首次在低价通道运算上使用了不恰当的float逐位等号，原日志／脚本保留；改为1e-12算术容差后通过，未变动任何输入、原生规则或账户。并独立确认真实标准路径在旧故障前99笔成交与v1诊断逐项完全相同。

## 已修复的旧故障与新的价格合约缺口

辅助诊断使用原生runner公开入口、原信号与同一财务配置，只移除artifact/bench跟踪身份，在异常抛出后读取traceback；没有改动执行方法、绕开validator或建立独立模拟器。它不是新增官方完整经济账户，也不提供部分窗口绩效。

标准路径确认原**2023-10-13 ATVI**的5股单位已正常退役，原生USD475已知未收款并购权益原样保留，spendable_cash仍为0，旧book及股票position均已消失。

之后标准路径于**2024-01-10 SIVB**中止：输入known为1，N与周度N有限，并不是缺历史N；过去20个session的名义最低价为USD0.001。被冻结的股票模型统一减USD0.01 tick，得到通道退出价约−0.009，触发`UNKNOWN_TURTLE_HELD_SOURCE_INPUT`的非正退出价守卫。辅助上下文共有117笔原生成交，仅用于定位，不据此计算年化或回撤。压力路径确认同一异常类别，但未另认证其首次日期和股票。

当前版本不把退出价夹到0、不删SIVB、不缩短窗口、不把0.01偷偷换成其他值。需要先明确低价股票的报价／订单增量、实际证券及市场身份和native输入合约，再另行冻结支持版本。修复cash claim不能证明这些条件已经满足。

## 下一项原始资料学习，仅作参考

[SEC历史Rule612 FAQ](https://www.sec.gov/divisions/marketreg/subpenny612faq.htm)区分NMS与非NMS适用范围、允许的订单价格与成交改善，并指出市场不必接受所有允许的次分订单。该2005解释不是每只股票、每个历史交易场所的实际tick档案。本轮web工具读取成功，直接HTML抓取被403拒绝，失败原文和receipt保留，没有重试或伪称完整原始抓取。

[FINRA Rule6434](https://www.finra.org/rules-guidance/rulebooks/finra-rules/6434)对OTC Equity Securities的报价／订单规定按价格区间区分最低增量，并列出2011年生效信息；其HTML抓取200、原文及SHA已保存。这不能仅凭`.US`代码或OHLC小数位就认证SIVB的历史身份、市场或实际可成交增量。两份资料未进入本版本信号或资金结果。

主要证据：`independent_verification.json`、`runtime/accounts.json`、`runtime/completion.json`、实际运行与bench读回、`debug_result.json`、真实异常上下文、`validation_amendment.json`、`tick_source_receipts.json`及最终`seal.json`。保留全部旧失败、未知与本轮工程错误；尚无新增通过50%／25%的多策略候选。
