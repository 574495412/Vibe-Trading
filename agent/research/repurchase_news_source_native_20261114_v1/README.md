# 公司回购新闻：原生来源验证，尚无新增收益

本批完成固定SEC清单的回购公告线索扫描，并核查2022年第一季度全部17份就绪来源命中文稿：14份原文明示当前授权披露，3份是旧授权下的执行安排/计划更新。新增本地原生`issuer_repurchase_news_at`，49项相关测试及实际来源读取通过。**这是新闻输入验证，不是新因子或资金回测；年化/回撤保持未赋值，50%/25%总目标未完成。**

## 全量来源与本批范围

沿用固定2022美国495股、2022-01-01至2026-09-30已封存Item8.01清单。6229条发行人记录中5861条原文就绪、368条未知；新扫描286份授权字面线索、1366个上下文，涉及142个发行人。关键词命中不能当作已经确认的授权，也没有证明全部回购公告都在这个类别中。

本批选完整首季度，不按股价或后续收益挑公司：该季度335条来源中314条就绪、21条未知。17份命中文稿已核查；另外297份非命中未获“无回购事件”认证。剩余269份全窗口命中文稿未审，范围尚未完整，不能把其他公司填成零新闻或直接生成全窗口因子。

总范围在扫描内容和结果前冻结。最初十份候选上下文在季度细分冻结前作过初览，之后选择完整首季度，未看价格/收益标签。阅读覆盖26732个去重候选上下文字符、另3179个完整Item8补充字符，并检查发行人封面身份；未阅读附件或声称读完所有申报全文。准确阅读范围和实际审核时钟见`reading_scope_note.json`。

## 原文支持的分类

| 类型 | 来源与保留条件 |
|---|---|
| 当前授权披露14份 | HCA、TSCO、AMCR、NWL、FMC、CMG、MHK、VRSN、WHR、LDOS、WAB、AMZN、AZO、NTAP。仅为披露的授权，不是已完成回购。 |
| 旧授权更新3份 | BMY是2021-12-10批准下的新ASR协议安排；XRAY引用2021年7月旧批准并签署ASR；SJM报告旧计划剩余额度及拟购计划。均不当作新增授权或已完成交易。 |
| 增量/比较口径 | 7份additional、2份increase、3份replacement、1份explicitnew、1份unspecified。NWL未写与旧计划的比较，不推断为首次或替换。 |
| 证券范围 | 当前披露12份明确普通股，AMCR包括普通股及CDI，TSCO的授权段未明确类别。TSCO附近分红段的commonstock不能替代该授权的证券范围证据。 |
| 批准与生效日期 | 当前8份有明确批准日，6份未知。VRSN明确的是生效日，不把它填成批准日；NTAP3月22日披露3月17日批准，保留两个时钟。 |

WAB披露增加后可用于购买的额度为7.5亿美元，不能当作“新增7.5亿美元”；VRSN的新增额度、原余额和新总额不同；FMC、LDOS、AMZN替换旧计划，不把旧额度再相加。金额只保留在证据原文，不抽取为数值特征或实际支出。

AMZN同份Item8中的拆股仍附股东批准条件；该条件不自动转嫁到另段董事会回购授权。BMY、XRAY的ASR交付、最终股数和结算仍有未来条件；SJM拟购数量也不是实际成交。所有记录`completion_status=not_certified`，不认证实际买回、现金支付或特定上市类别的购买。

## 原生接口、时钟与验证

原生所有者复用`issuer_event_news_at`/`issuer_policy_news_at`处理来源字节、发行人和版本及复核时钟，再投射明确的授权条款。`terms_known_at`独立于通用关系审核；未审或未来条款保持未知。日期必须有精确原文，未知值不能用公告日补齐；新的未审版本会使旧审核失效。未改旧接口或共享策略。

实际49项测试通过，19项新增、30项旧接口回归，退出0/JUnit/代码散列保留。先在原生`admit_policy_document`重放17份完整原始头部及正文，逐项与封存admission一致；再执行153次新入口与17次旧入口读取。覆盖来源前/可得前/精确可得时刻、实际审核前后、条款延迟、未来文档/审核前缀及旧列完全相同。

真实审核发生在2026年；采用真实审核时钟时，2022年历史条款准入为0。另行明确复制审核表，才测试sourceacceptance+1h的回溯场景，其中14条当前授权、3条旧计划更新可读。该复制仅是反事实处理假设，不改真实审核时间，不声称当年已有此分类器或已认证first-seen。后续任何收益只能在明确的数据合同下另行验证。

独立程序不调用新接口或分类器，重读6229个来源结果及全部就绪文稿，复算286/1366库存，核对17份审核的493个条款/关系/文档字段及10对有明确文本的日期。它验证谱系和字段一致性，**不是第二位独立人工语义标注者**。原未知、未审和证券类别限制均未清除。

## 外部来源与本地边界

参照[QuantConnect Corporate Buybacks文档](https://www.quantconnect.com/docs/v2/writing-algorithms/datasets/smart-insider/corporate-buybacks)及[官方数据源仓库](https://github.com/QuantConnect/Lean.DataSource.SmartInsiderIntentionsTransactions/tree/75592e5e4b3e461b8adb3aaea58ed86e2721de3c)，固定提交`75592e5e4b3e461b8adb3aaea58ed86e2721de3c`。原生DocReader非截断分片读取README、Intention/Transaction及各Universe源码；保留原始字节和偏移。源码区分授权数量/期间与实际交易日/执行值，支持本批把意向和执行分开的数据设计，不构成收益认证。

仓库APIlicense字段为null；四个C#文件各自有Apache2.0版权头，不能把null称为已经取得供应商数据授权。没有执行LEAN、复制其交易代码或下载SmartInsider数据。本地SEC人工审核不是供应商完整事件流，不声称复现其市值/回购比例筛选或示例策略收益。本文不复现NBER论文长期组合收益，亦未下载/声称读完该论文。

## 状态与继续门槛

本批新Registry定义、factor_analysis、资金账户和bench均为0，未注册有效alpha。完整新闻因子仍需更多来源核查、明确样本覆盖和事件去重、冻结特征及真正对应的前瞻标签，再走Registry/factor_analysis；组合收益必须实际经过hypothesis/config/SignalEngine/backtest/bench链，不能用本批读取调用数代替。

后续沿用原2023-04-03至2026-09-30、USD10000、固定2022US495、无杠杆整数股/原生结算、排除全部现金分红、单边0.3%佣金/最低USD1/0.1%滑点及全项双倍成本。原34.40%/19.98%基准和所有失败保留。本批2022Q1仅是来源/输入检查，不是原账户全窗口新闻覆盖。

原准备器的计数与上下文列表同名导致一次dict构造中止，发生在0因子/0账户；原脚本/日志保留，`prepare_v2.py`只区分这两个报告字段，原线索规则、范围和冻结协议未改。源码参考共9次HTTP请求；没有新SEC正文、股票OHLC、分红或公司行动流水采集，没有订单、部署或服务变更。

证据：`protocol.json`、`inventory_results.json`、`review_protocol.json`、`manual_reviews.json`、`manual_review_summary.json`、`implementation_freeze.json`、`native_results.json`、`lineage_verification.json`、`reading_scope_note.json`及`evidence_manifest.json`。
