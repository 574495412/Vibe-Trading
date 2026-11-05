# 美股 NEGACCR + 等权：独立前向研究 v1

`US-NEGACCR-EW-ARK10-FWD-v1` 已于2026-11-05按用户“放宽标准”的明确授权，
正式进入本地研究模拟盘。准入依据为已知历史含成本回放、执行与账本核验及限制
评审；**历史留出未核实、独立样本外未证实、尚无前瞻盈利证明，真实下单关闭**。
实际政策、引擎、原委托和调仓日历不变，原26股收益不转移给本账户。

采集器仍调用 `src.factors.zoo.core.negaccr.compute` 与
`research_portfolio_weights.quality_equal_weight_targets`。冻结信号/账户创建文件中的
旧 `not_promoted` 标签保留，当前资格以[带生效时间的准入登记](../cross_market_promotion_20261104/retrospective_paper_activation_20261105_v1/README.md)
和统一 `status.py` 为准。以下较早章节保留各次研究发生时的状态。

原 26 股名单及原冻结程序未在工作区找到。本版本明确使用现有 `TradingAgents/data/research/equity_pit_20261026_v001/identities.json` 的完整 10 股历史披露集合，策略规则与来源 SHA 固定于 `policy.json`。它没有继承原 26 股、ILLIQ 或其他历史研究的收益结论，也没有按当前得分删除或替换成员。EXAS 仍保留在分母中。

## 2026-11-05：并购应收的估值敏感性

保留原交易路径，将EXAS毛应收分别减值0%、25%、50%、100%。100%减值后，
质量/等权全期累计收益仍为+31.30%/+56.78%，但2026至9月底子区间变为
−2.51%/−1.36%。全期正收益不完全依赖该项应收，子区间表现则受其估值影响。
7512条情景日净值已用独立组件算式核对；65项原绑定输入不变。此项不模拟重新
定仓、不产生到账现金或晋级，见[方法、八条曲线及局限](merger_claim_sensitivity_20261105_v1/README.md)。

## 2026-11-05：完整ARK10历史执行情景

补齐EXAS候选后，已完成2023-01-03—2026-09-30的939交易日、45次决策连续账户。
基础质量规则在整股、30bp佣金、10bp滑点、容量及历史T+2/T+1模型下累计+48.52%、
收盘回撤40.50%；同目标仓位等权+69.17%、回撤33.57%。净值包含不可再投资的
EXAS并购毛应收17220/12390美元，实际到账及适用税费仍未知。初次核对31份原始
年报93项字段；后续已从SEC完整申报补齐其余18份，49份/147项全部一致。
旧日期后缀命名空间误拒已修复到历史专用模块，初次失败保留。
这是基础规则的已知历史情景，未回填11月的TSLA人工例外，不是独立前瞻或晋级。
见[完整结果、原件覆盖与执行边界](historical_execution_20261105_v1/README.md)。

## 2026-11-05：年度财务原件缺口清零

18份新增原件以完整SGML字节范围提取，经另一套lxml解析、CIK/申报编号/年度和
接受时间交叉核对，全部与冻结输入一致。现覆盖437/437可用公司/决策状态，
13项UNKNOWN仍保留。另归档TSLA非财务修订原文，支持既有精确链条判断。

历史解析增强已隔离为 `historical_filing_parser.py`，前瞻政策绑定的原文件恢复
原始字节；实际封存/加载复核与38项测试通过。旧政策、权重、委托与收益均未改动。
见[下载、两种解析、时钟核对及源码绑定修复](historical_original_completion_20261105_v1/README.md)。

## 2026-11-05：原件复核与TSLA非财务修订

对15:46封存快照的9个已知基本面成员完成当前财务值核对：5家/15字段通过
原始iXBRL的CIK、无维度上下文、年度、美元单位、比例及符号核对；TDOC/COIN
的6字段由已下载官方年度PDF逐页核对；NTLA/CRSP的6字段通过SEC原始报表网页
核对。后两家本地原件下载仍为403，不能称全部9家都已实现本地iXBRL自动复算。
EXAS虽有财务值，仍不可交易，未被重新加入仓位。

TSLA最新10-K/A只补PartIII治理信息等，未修改原年报的财务披露。已在原10-K
及同accession的companyfacts中找回CFO14747000000、归母净利3794000000、资产
137806000000美元，NEGACCR为0.0794812998。当前冻结政策仍把最新不可用修订
标为UNKNOWN；不能把数据存在的事实和现有解析政策混为一谈。

仅用于输入修订影响分析：若显式承认该非财务修订链，质量前五将由XYZ换入TSLA，
现金目标32.8%降为28.0%。这项原件核验当时只做影响分析；后续显式集成见下节，
旧核验文件及原委托均保持原样。

5项新解析边界测试通过。自动原件核对的初次部分失败、所有403/404响应、PDF
和网页证据等级均保留。详见 [本轮核验与剩余验证范围](original_audit_20261105_v1/README.md)。

## 2026-11-05：有生效时点的输入修订

新增 `US-ARK10-INPUT-FILING-RESOLUTION-v1`，在2026-11-04 17:51:30 UTC登记，
仅限已审阅的TSLA `0001104659-26-053166` 修订与原始财务申报
`0001628280-26-003952` 的精确链条。原政策、公式、股票池、费用与权重规则不变；
新快照显式记录输入政策版本，旧快照继续使用自己的冻结程序。

启用时在捕获命令中添加 `--reviewed-amendments`。每份新快照自带解析程序、
修订政策、原始财务HTML、下载回执及人工审阅记录，并校验各自SHA。
登记前、原财报过期、CIK/年度/数值不符、增加未审阅修订，或修订出现任意目标
财务字段时均不继承旧值。修订原件本地下载仍失败；其非财务性质依据SEC网页
说明的人工审阅，不能称为通用自动识别或完整原件自动复核。

新快照 `snapshots/20261104T175318.386610Z/` 实际重新获取公共来源，可用因子成员
从8增至9，质量前五为TDOC、CRSP、ROKU、TSLA、COIN，现金参考权重28%。
新旧快照均已离线复现，45项信号、证据、账户和对照相关测试通过。
原首次9笔待执行委托未变，新增观察只记来源检查点；后续目标仍须满足原调仓日历。
结果是输入修复与前向观察，正式晋级仍未完成。见
[启用及账户隔离记录](reviewed_amendments_activation_v1/README.md)。

## 运行

历史输入的后续核查已找回完整EXAS缺口候选，并整理出原账户范围内807个退市前
交易日。64日新增公开表格与既有候选逐值一致；跨源边界冲突和并购实际现金到账
仍有待解决。上述明确假设的完整历史情景已完成，但未因此晋级。详见
[EXAS行情来源与差异量级核查](historical_gap_20261105_v1/README.md)。

环境是 `/tmp/vibe-factor-repro-20261103/bin/python`，依赖 pandas、requests、exchange_calendars **4.13.2** 及本项目 `agent/src`。每次捕获必须指定全新的目录；程序主动拒绝覆盖已有目录。

```sh
PYTHONPATH=/Users/chrise/GitHub/Vibe-Trading/agent \
/tmp/vibe-factor-repro-20261103/bin/python \
/Users/chrise/GitHub/Vibe-Trading/agent/research/us_factor_promotion_20261104/signal.py \
--capture --output /absolute/path/to/a/new/snapshot
```

每次输出：`signal.py`、`policy.json` 的冻结副本，30 份原始来源响应，含 URL/HTTP 状态/大小/SHA-256/请求及观测时间的 `capture.json`，及 `signal.json`。原始数据目录被 git 忽略；不要公开再分发第三方行情。捕获失败会留下真实失败状态，不把缺值填为 0。

离线复现应调用该快照自己的冻结代码，不使用日后修改的入口代码：

```sh
PYTHONPATH=/Users/chrise/GitHub/Vibe-Trading/agent \
/tmp/vibe-factor-repro-20261103/bin/python \
/absolute/path/to/a/snapshot/signal.py --output /absolute/path/to/a/snapshot
```

程序核对每份原始输入 SHA、冻结策略、拥有模块的计算结果及已有 `signal.json`。除重新计算时钟以外的差异会报错；不改写已冻结信号。依赖的共享因子模块若变化，绑定 SHA 或结果也会使既有快照复现失败。

## 信号规则与边界

- 固定 10 股：TSLA、ZM、ROKU、PATH、EXAS、NTLA、CRSP、TDOC、XYZ、COIN。CIK 与 SEC 当前 ticker 逐个检查；这种关联不是完整证券身份主表。
- 因子为 `(CFO - NetIncomeLoss) / Assets`。保留 SEC 的原标签：`NetIncomeLoss` 是 **Net Income (Loss) Attributable to Parent**，不是擅自改为含非控股权益的利润。只接受同一 accession、年度期间及 USD；收入与 CFO 起始日须一致，资产分母须正。
- 原政策按最新可用 10-K/10-K/A 的 acceptance + 1 小时判断；不完整则未知，不自动回退。上节显式修订只有已审阅精确链条的例外，财务新鲜度仍起算于原申报。当前companyfacts不代表历史保存版本；当前值原件复核的覆盖和局限见上文。
- 满足当前身份和已完成日线参考条件的成员，各分配 `32% / 10` 基础权重；其余基础份额留现金。质量层是 `48% × 有效成员数 / 10`，平均分给最高 5 个；不足 5 个则全层现金。共享权重函数先计算，再由适配器把不合格成员原基础权重留现金。所有值与独立 Decimal 重算逐项核对。
- 日线只取当时已经完成的交易日。下一次月末决策是 XNYS 月末收盘后 5 分钟；最早参考建仓时刻严格在捕获以后。参考日线和目标权重不是可成交报价、订单或成交。

## 已完成证据

正式冻结快照见 `snapshots/20261104T145549Z/`，完整检查收据见 `VERIFICATION.json`。更早 `20261104T145000Z` 是首次手工 Decimal 适配快照；`20261104T145043Z` 已绑定工作区核心。均保留原样，不能用较晚的代码版本冒充较早已冻结的策略。最终快照额外修正月末收盘至收盘后 5 分钟之间的决策时钟边界，计算规则和策略 ID 未变。

9 项测试涵盖最新年报不可用不回退、未来年报变化不污染先前时点、财务期不匹配、未知值保留、成员失效现金处理、少于 5 个有效成员、正式因子与 Decimal 一致、不可覆盖快照，以及月末决策窗口。测试命令：

```sh
cd /Users/chrise/GitHub/Vibe-Trading
PYTHONPATH=agent PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
/tmp/vibe-factor-repro-20261103/bin/python -m pytest \
agent/research/us_factor_promotion_20261104/test_signal.py -q --import-mode=importlib
```

下一阶段需要积累冻结之后的独立输入、真实可得的成本与执行假设、基准账户、公司行动及完整资产净值路径，按根任务统一门槛评估；当前结果不能替代含成本样本外验证。
