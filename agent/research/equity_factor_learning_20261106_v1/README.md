# 股票因子与组合：网上学习及下一轮选题

2026-11-06。**现有股票组合不是历史最优；本轮发现了更值得检验的完整方法，但尚未验证新的策略“大幅优于现状”。** 这是来源学习、代码核对、输入调查和原生登记结果，不是新收益榜单。没有新增回测、下单或改变模拟盘。

## 研究重点

下一轮优先研究不同经济来源的信息，并连同股票池、选股、持仓、退出及成本一起复现。排序依据是规则价值、与已有研究的区别和实现条件，**不是尚不存在的本地收益**。

| 优先级 | 方向与原始来源 | 学到的完整逻辑 | 当前判断 |
|---|---|---|---|
| A 美股 | [标准化盈利意外 SUE，QuantConnect](https://www.quantconnect.com/research/15369/standardized-unexpected-earnings/) | 每月从流动性前1000、价格大于5美元的股票筛选；用季度EPS同比变化及历史变化波动标准化，买有效排名前5%，等权持有至下次调整 | 最先补齐EPS历史并检验；与已有EQ净利润改善不同。教程存在收益展示矛盾、零方差及季度采样问题 |
| A 美股 | [Conservative Formula，Robeco](https://www.robeco.com/files/docm/docu-20230222-guide-to-conservative-investing-us.pdf) | 最大1000只→三年低波动500只→净股东回报与动量较强的100只，等权、季度调整 | 有吸引力的互补组合；指导书未给齐所有细节，原论文下载失败保留。需确认净回报定义与历史股票池后冻结实现 |
| A 港股 | [恒生港股通质量增长低波动，官方方法](https://www.hsi.com.hk/static/uploads/contents/en/dl_centre/methodologies/IM_hsqglve.pdf) | 质量与增长筛出75只，再取低波动50只；有流动性、缓冲区、金融业特例；自由流通市值加权，单股10%上限 | 港股独立主线；已读2026年6月v1.2。需要历史港股通范围、财务及股本数据，固定十股池无法复现 |
| B | [便宜股＋Piotroski财务质量，QC作者修正版说明](https://www.quantconnect.com/research/15728/piotroski-f-score-investing/) | 在高账面市值比股票中选择年度F-score为8或9的公司 | 有别于单纯质量选股；旧文43.224%年化不能移植给修正版。完整修正版代码和调仓时钟尚未取得 |
| B 方法 | [AQR：股票层面联合评分](https://www.aqr.com/insights/research/white-papers/long-only-style-investing) | 先联合评价每只股票的价值、动量，再构建组合，与两个单因子组合各买一半作对照 | 值得学习组合构建；论文不是完整开源优化器，不代表此前失败组合可以直接翻案 |
| B 研究 | [Novy-Marx：基本面动量](https://www.nber.org/papers/w20984) | 研究SUE、公告三日超额收益及价格动量的关系，控制已有价格表现 | 提出“盈利新闻相对于此前涨幅”的方向；原文多空/回归证据不等于现金账户，公告日不能用财报申报日代替 |
| C 对照 | [QuantRocket QMOM源码](https://github.com/quantrocket-codeload/qmom/blob/4f822994040a4cde56aa828facddea033b7a472e/qmom/qmom.py) | NYSE筛选、90日成交额过滤、12−1动量前10%、平滑度再选一半、季度前一个月调整 | 适合学习完整实现，不列为优选：作者2010—2017示例年化7.7%、回撤39.0%，且成交额替代市值筛选。见[作者回测](https://www.quantrocket.com/codeload/qmom/qmom/Part2-Moonshot-Backtest.ipynb.html) |

## 这次真正补上的认识

1. **因子多，不等于信息多。** 本地已有Q与O排名相关性中位数0.954，Q与S为0.837；只是特征相关，不是收益相关。继续增加相似盈利指标，未必增加选股能力。出处：[已有输入诊断](../broad_factor_inputs_20261105_v1/README.md)。本轮把盈利新闻、净发行/股东回报、股票层面组合构建放到更前。
2. **盈利意外有不同定义。** QC季节性EPS差、OpenSourceAP扣历史漂移的意外、分析师实际值减一致预期，不能混称同一个因子。已有EQ/SQ不是这些方法的精确复现。NBER工作论文还提示，简单把盈利和价格动量相加并非唯一构建方法；这属于特定研究结论，须在本地检验。
3. **净股东回报不能只看回购。** 分红、回购、发行及优先股调整的定义会改变排名；股权激励费用也不是净回购的等价替代。OpenSourceAP的会计NetPayoutYield与Robeco简明公式不能仅凭名称绑定。
4. **学组合时同时学换手控制。** AQR联合构建研究、恒生50/100缓冲区都给出可检验机制。[AQR交易成本研究](https://www.aqr.com/insights/research/working-paper/trading-costs-of-asset-pricing-anomalies)也说明不同因子的成本承受能力不同；其中机构交易成本数字不能直接套给我们的最低佣金小账户。
5. **公开源码也要逐项核对。** QC SUE引言Sharpe为0.602对0.43，结论为0.83对0.88；Piotroski旧代码比较三个月/十二个月字段，而作者2025年说明才改为年度数据、便宜股筛选。OpenSourceAP元数据与源码也有差异，详见[源码发现](SOURCE_FINDINGS.md)。

## 因子学习覆盖

固定了[OpenSourceAP/CrossSection](https://github.com/OpenSourceAP/CrossSection/tree/9f053398c4995651d822e90d81526d0644c6f3e5)提交，保存331行信号元数据，逐项筛看14条：账面市值比、毛利盈利、应计、EPS意外、预期修正、盈利意外连续性、净派付、总派付、净发行、12月动量、52周高点、行业动量、年轻公司动量、客户动量；阅读其中9份Python定义。

**331行目录不是331个已经复现的策略。** 部分定义此前已经研究，本次保留其已有失败/未知结果并注明复用。预期修正需要历史一致预期，客户动量需要历史客户关系；不能用当前数据回填。AQR QMJ与global-q作为因子结构资料，未把多空因子回报列成我们的股票账户收益。

GitHub两份版本固定：QuantRocket `4f822994040a4cde56aa828facddea033b7a472e`（Apache-2.0），OpenSourceAP `9f053398c4995651d822e90d81526d0644c6f3e5`（GPL-2.0）。仅供研究阅读，未执行或复制其实现到交易模块。

博主/视频也纳入索引：[Jack Vogel因子投资问答及章节](https://alphaarchitect.com/factor-investing-deep-dive-with-jack-vogel/)、[对应YouTube](https://www.youtube.com/watch?v=d-vZm962L5Y)、[Pim van Vliet访谈](https://podcasts.apple.com/us/podcast/low-volatility-investing-and-the-conservative-formula/id1490296778?i=1000581779013)。已读发布方简介和章节目录；YouTube获取受限，**未观看视频或取得完整字幕**，不据此编造讲者结论。

## 数据调查与执行顺序

新增扫描本地504份companyfacts文件：501份可解析、3份原有非JSON响应明确保留。481份出现普通股回购标签，287份出现普通股发行现金标签，498份有基础/稀释EPS标签。这里只统计“曾出现字段”，不是同一历史时点覆盖率；不能据此把缺失发行填零。

此前完整22500个发行人月份中，稀释EPS同份报告同比对可用16761个（74.49%）。**仍未认证连续八个季度的创新序列、跨文件拆股口径或原文EPSPXQ定义。** 港股所需财务、自由流通股、历史资格及规则版本，不能由美股SEC资料替代。

按下面顺序进入原生研发：

1. 补齐SUE的可得时点、季度序列及拆股单位；完整原始定义与SEC改编分别标记。先做SUE单因子，再考虑已取得事件时间的公告反应扩展。
2. 完成Conservative Formula原始细节及净派付输入核对；在相同股票范围比较完整组合与各组件。原100股持仓与小账户缩减持仓是不同策略。
3. 港股单独补历史港股通/财务/流通股/整手合同，按所选规则版本复现HSQGLV；不得将2026规则冒充所有历史版本。
4. 候选具备明确规则后，使用原生factor registry／factor_analysis、hypothesis→config→SignalEngine→backtest→实际bench回读，给出完整历史净收益；保留失败。只登记来源不算回测。

评价继续遵从用户要求：**历史足以排名，不追加前向盈利门槛。** 同市场、窗口、资金、成本及账户约束下按净年化比较，保留35%最大回撤条件；同时报告相对当前组合和强对照的差额。美股对照必须包含SPY、MTUM、QUAL/MTUM及QQQ，港股包含2800和当前策略。QQQ不同资金及分红规则必须分组，不能一概当回撤超限删除。[已有历史审计](../all_project_historical_audit_20261106_v1/README.md)仍是现状依据；原生QQQ同合同缺口需要补齐，不用旧引擎结果冒充。

## 交付与完成边界

- [来源、7份方法卡与14条因子定义](source_catalog.json)
- [来源下载收据](capture_manifest.json)、[补充来源](additional_capture_manifest.json)、[固定GitHub版本](repo_manifest.json)
- [原生文档读取收据](document_receipts.json)：前三份PDF共63页；另保存44页NBER提取记录，总107页文本提取。方法相关部分已阅读；不声明逐页图表视觉核对。
- [输入调查与原始文件散列](data_readiness.json)、[已有定义去重](deduplication.json)
- [原生登记及实际状态](registration_summary.json)：5份策略来源定义，实际状态为`created`、`unvalidated`，bench为空；另2份研究方法卡未伪装成完整策略。
- [本轮检查与散列](verification.json)

**本轮完成来源学习与候选整理；“找到大幅优于现状且有完整本地历史证据的新策略”尚未完成。** 没有把作者宣传收益、因子多空回报或注册成功当成该目标完成。
