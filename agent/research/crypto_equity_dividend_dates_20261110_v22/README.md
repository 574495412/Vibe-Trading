# 加密策略迁移至港美股：日期缺口解决与原生工程核验 v22

2026-11-10。本轮解决最后两条日期来源缺口，累计有条件分红合同覆盖176/176条。原生合并估值簿与3768条既有逐事件结果一致；另实际执行4次隔离原生工程回测，回读4条SQLite bench，核对80条净值和8笔成交。**这些结果验证日期、资格与现金处理，不证明港美股策略收益率、利润和完整交易段胜率提高。整体目标继续ACTIVE。**

## 最后两条合同

盈富基金2025年4月公告的真实HKEX目录标题为“Announcement”，文内标题才是“Dividend Announcement”。本轮取消标题过滤后，在同一股票、同一日目录找到签署通知19:17和分派表19:18两个发布时间，均为2025-04-24香港时间，早于4月29日除息。金额为每单位HKD0.22，发行人应付日为5月30日，原件相关页已实际观察。

目录共3条：两份PDF和一份交易资料XLSX。原PDF专用解析器显示3条总记录但只列2份PDF，其不完整标记原样保留；本轮补充按所有格式解析，3条目录行全部对上，并未将XLSX当作遗漏PDF。证据见[fund_listing_all_formats.json](fund_listing_all_formats.json)、[fund_date_queries.json](fund_date_queries.json)。之前基金当前目录effect_date=2025-06-30的字段与PENDING记录未覆盖，明确以独立HKEX发布时间解决首次公布时钟，而非凭PDF署期或路径日期倒填。

中国移动公告原件的除息日仍保留2023-09-01，金额HKD2.43、应付日9月25日。9月1日实际全日休市；冻结行情的随后首个会话为9月4日。此前目录将9月4日记录为事件日，与发行人合同日期代表不同概念。本轮没有声称找到发行人将除息日改为9月4日的修订。

所属原生账户既有实现会在实际会话开盘处理日期不晚于该会话的待处理事件，早于当日买入。输入中保留合同日期9月1日；实际journal记录processed_session=9月4日。HKEX休市网页的新闻日期9月1日和当前Updated日期12月18日分别记录，未声称掌握其最早发布时间戳。原件、会话轴和说明见[market_closure_evidence.json](market_closure_evidence.json)、[eligible_source_event_facts.json](eligible_source_event_facts.json)。

## 来源汇总与估值检查

| 项目 | 实际结果 |
|---|---:|
| 本轮新增合同 | 2条 |
| 实际观察PDF相关页 | 5页 |
| 本轮原生逐日每股检查 | 39条 |
| 累计有条件分红合同 | 176条、11个证券 |
| 合并原生估值簿对照 | 176个事件、3768条结果全部相等 |
| 剩余来源合同缺口 | 0条 |
| 已确认最终港币金额晚于除息开盘可知 | 40条 |

[all_event_facts.json](all_event_facts.json)和[all_native_source_configs.json](all_native_source_configs.json)合并v17、v19、v20、v21及本轮不重叠事件ID，完整对应原176条目录。新合并的TimedDividends逐项结果与此前单事件估值对照，见[combined_native_per_share_reconciliation.json](combined_native_per_share_reconciliation.json)。没有把既有3768条说成新增交易或新增策略回测。

全部合同仍带有其原有条件，包括至少31条普通T+2日期重建、发行人预定付款/支票寄发场景、未知券商到账和税务身份。176/176说明来源合同覆盖，不代表券商托管、实际净得款或全股票池策略已经准入。4个既有不支持公司行动及总回报特征的因果修复要求仍未取消。

## 四次实际原生工程回测

通过项目0.1.18的hypothesis→configuration→scaffold SignalEngine→backtest→link→实际SQLite bench回读执行，运行目录位于本轮runtime/accounts_v1，未连接运行服务或券商。用原始名义OHLCV、10万港元、明确整手、既有费用/滑点和0.1%前一日成交量上限，0%预扣仅为毛额工程场景。固定事件前买入不构成可投资alpha。

| 工程案例 | 日期和行为 | 观察到的结果 |
|---|---|---|
| 中国移动合同日期 | 8月30日买入，保留9月1日合同日 | 9月4日处理；1500股对应HKD3645毛额 |
| 中国移动处理日对照 | 同样持仓，将日期显式改为9月4日作诊断 | 5个财务文件与合同日案例逐字节相同 |
| 中国移动除息会话买入 | 9月4日才买入 | 没有旧股息索赔、估值或入账 |
| 盈富公布时钟解决后 | 4月28日买入、4月29日除息 | 4000单位对应HKD880毛额，付款日前锁定 |

4次均成功，4条bench均实际recorded并回读，4个工程artifact全部disabled。80条实际净值按实际原生成交、费用、名义收盘和来源股息逐项对账，最大净值误差1.46e-11港元、现金误差0。不是额外生成的策略账户或官方结果登记替代运行。

5个相同财务文件为equity、fills、trades、positions和cash journal。股息journal除诊断案例显式增加的来源注释外，所有字段完全一致；公司行动journal明确保留不同合同日期与相同处理会话。首次校验误要求来源注释也逐字节相同的失败日志已保留，修正后只允许这一预先声明的来源字符串差异，没有放宽财务核对。结果见[validation.json](validation.json)、[native_source_cash_rows.csv](native_source_cash_rows.csv)。

本轮未修改原生引擎。TimedDividends与现金账户均为本地扩展，不称为上游功能；既有717通过/1跳过测试未重新执行或计成本轮测试。旧公告、因子输入、账户实验和失败均保留。新增两条的旧特征除息行与面额对账，见[legacy_native_feature_reconciliation.json](legacy_native_feature_reconciliation.json)。中国移动使用目录/实际处理行9月4日对账，同时保留原生事件合同日9月1日。

## 仍待完成的策略工作

累计40条时钟问题确认旧特征仍需修复，尚未量化利润偏差。下一步在原生所属模块生成按当时已知信息计算的分红与总回报特征，检查未来公告、汇率扰动和数据截断不会改变此前输入及信号。再重新进行注册因子/factor_analysis和受支持SignalEngine组合，执行完整原生回测/bench，在统一费用、完整交易段和回撤口径下比较港美股的净收益率、利润与胜率。独立验证、模拟观察及实盘继续分开记录。

本轮投资候选、部署、下单和运行服务变更均为0。来源覆盖齐全不作为目标完成标准；整体策略仍NOT_ADMITTED。冻结与最终核验见[completion.json](completion.json)。
