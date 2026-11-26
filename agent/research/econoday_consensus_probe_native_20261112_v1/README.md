# 公布前一致预期：Econoday 来源探测

本批完成输入探测，**没有获得合格的宏观超预期信号，也没有新增策略或收益结果**。发现两条真实周报中的候选预期，因年度季调口径没有确认，原生准入保持未知。

来源为 Fidelity 公开刊载的 [Econoday 周报](https://fidelity.econoday.com/byshoweventarticle?cust=fidelityFIPlus&fid=579802&lid=0&year=2023)。正文印刷日期为2023-05-05，前瞻部分覆盖5月8日至12日，列示4月美国整体／核心 CPI 同比预期5.0%／5.5%，公布时间为5月10日12:30GMT。URL及页面标题中的周起始日期不替代正文刊期。原文HTTP200、53,201字节和实际SHA256见[source_receipt.json](source_receipt.json)。只解析前瞻Consensus部分，不把回顾段、环比、外国CPI或其他指标混入。

统计量依据是 Econoday 在[2019年署名新闻稿](https://www.einnews.com/pr_news/484769640/econoday-delivers-live-and-historical-economic-data-to-ai-and-algorithmic-trading-firms)中对调查中位数的说明；先前公开web读取和后续直连HTTP403分别保留，不能把403响应当成方法文档，未重试或轮换身份。[方法复核](methodology_review.json)明确记录了这一证据边界。指标定义链接重定向至Fidelity临时不可用页面；历史方法PDF的web读取返回404。原文不明示年度季调口径，因此不自动赋值NSA。

发布日期只有日，没有精确小时。本批明确假设纽约当地该日结束后再加1小时可得；这是研究时间模型，不能认证历史首次发布或分发版本。原始解析器连统计量也不默认填入；外部方法证据与源数字分开记录。

调用现有原生 `macro_surprises.admit_macro_surprises`，复用原先已修复并封存的168项BLS初次公布合同。两条候选与BLS参考月、指标、单位、年变换和公布时间核对一致，但季调口径仍是UNKNOWN。输出为166项无公布前预期、2项季调口径不匹配，**有效超预期0项**，均不填零。原先零一致预期研究保持原状，不追溯改写。

[33项相关测试](tests.log)通过，覆盖原始来源、回顾／前瞻隔离、国家和变换识别、日期及重复字段拒绝，以及缺统计量或季调口径时的原生拒绝行为。新增 `econoday_weekly_consensus` 是本地输入扩展，不是上游历史调查API、因子或账户模拟器。

取得2023年公开文章索引仅用于确认可查的历史来源，尚未抓取全年预期或认证完整覆盖。确认指标定义／季调口径和可得时钟后，再考虑扩充来源；当前不将这两条候选用于仓位或收益验证。没有新增分红／公司行动数据、Registry因子、factor_analysis、账户、bench、订单、部署或服务变更。50%年化／25%回撤目标保持未完成。

[输入协议](protocol.json) · [候选原值](parsed_candidates.json) · [原生准入计划](admission_plan.json) · [结果](results.json) · [访问回执](reference_receipts.json)。原始HTML、源哈希和native_admission.csv保留在ignored runtime。
