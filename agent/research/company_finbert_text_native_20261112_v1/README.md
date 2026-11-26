# 公司公告文本：原生研究输入扩展

本研究仍在采集与离线分类阶段，**尚无新的因子效力、原生账户或 bench 结果**，不能据此宣称提高收益。目标仍为同口径完整账户扣费日历年化至少50%、最大回撤不超过25%。

宏观与事件研究的已有结果见[复核记录](../macro_news_participation_native_20261112_v2/README.md)：FOMC、CPI／就业状态、公布后个股反应、抽样新闻覆盖／文档语调、FOMC 文本和宏观交互已研究，全部已完成候选均未通过50%／25%。历史公布前市场一致预期仍缺失；不能以预测模型的估计值冒充市场共识。

这里新增的是**发行人业绩公告文本信息**。原基线已使用8-K Item2.02后的价格反应，因此不把相同公告事件重新包装成独立因子。原始选择清单有7,459个不同公告、18,929个事件决策映射；每份附件只采集一次，并沿用原事件选择和披露时间。它不代表连续、全面的媒体新闻情绪。

文本使用固定2022年版本的 [ProsusAI/finbert](https://huggingface.co/ProsusAI/finbert) 离线分类，权重 SHA256 已校验。模型仅给正／负／中性文本概率，不预测股票收益。原生输入模块校验发行人、accession、原始披露及决策时钟、模型身份和逐句概率。歧义发行人、缺少唯一支持附件、无法提取叙述等均保持未知。当前采集与提供者元数据不能认证历史首次可得。

[输入协议](protocol.json)在首次分类前冻结；[清洗修正](text_cleaning_implementation_amendment.json)记录了首次推理前发现的免责段落识别问题。[验证协议](validation_protocol.json)沿用原股票池、账户、成本、仓位、Top10/drop1和42个月度决策。计划先通过 Registry／factor_analysis 比较原始文本、覆盖对照和组合，再通过支持的 SignalEngine→hypothesis/config→实际原生 backtest→真实 SQLite 初始 bench 比较6个账户：原基线、75/25文本组合、相同覆盖的中性对照，各含标准与双倍成本。它们目前都是待执行项。

首轮采集在365份记录处触发3GiB磁盘保护，已保存全部状态和分类输出于[runtime/attempt1_disk_floor](runtime/attempt1_disk_floor)。约200MB原始字节无损归档为9.4MB，原始来源回执及字节哈希不变；仅处理本任务新生成的文件。详见[存储说明](storage_amendment.json)。[明确续采记录](runtime/resource_resume.json)保留中止历史，复用已请求来源，只对未请求部分及零请求的资源中断事件继续；不重试来源拒绝，不改信号规则。新来源现采集后立即无损归档。

工程验证包括原始文件及模型身份、来源拒绝后全局停止、资源停止与来源拒绝的区别、概率运算和未来时钟拒绝、压缩往返、逐文档独立推理及重载模型输出完全一致。详见[input_tests.log](input_tests.log)、[inference_audit.json](inference_audit.json)、[resource_resume_audit.json](resource_resume_audit.json)。Registry文本因子保持research；登记不是经济验证。

实时进度分别在[capture_progress.json](runtime/capture_progress.json)与[inference_progress.json](runtime/inference_progress.json)，进程指纹在对应process文件。进度文件自身不能证明进程存活，应同时检查实际PID／命令和终止文件。完整采集、分类及归档终止状态均成功前，[build_inputs.py](build_inputs.py)拒绝生成供收益研究使用的输入；[部分输入拒绝记录](incomplete_gate_audit.json)保留。

后续执行链现已补齐：[prepare.py](prepare.py)通过原生Registry／组合模块／factor_analysis生成输入，[run_native.py](run_native.py)走项目实际工具生命周期，[evaluate.py](evaluate.py)读取真实账户和SQLitebench并核对原始基线及中性对照。[五个既有原生支持文件](native_harness_sources.json)逐字节复用，含实际持仓换仓、现金和个股日历核对。新增[8项框架测试](harness_tests.log)分别验证缺失回退、覆盖控制、固定账户参数、完整输入门禁及实际进程观察；它们与之前82项输入／Registry测试不同，也不代表已执行回测。

随后工具／回合中断导致三个研究进程停止，旧进度文件仍显示running。实际PID和旧工具句柄均不存在后，[recover_interrupted.py](recover_interrupted.py)明确恢复：保留1,970份已完成采集和1,968份评分，只隔离一个没有完成记录的目录，不声称该目录从未发出请求；所有已记录的来源拒绝均会阻止恢复。旧过程状态及未提交目录在`runtime/interrupted_20261112T132621Z`保留。模型、输入、信号、账户合同未改，仅增加有校验的评分缓存复用；旧实现散列与新实现差异存于[interruption_resume.json](runtime/interruption_resume.json)。

恢复后的1,968份评分、1,970份源结果均与中断前逐字节相同，三个新进程已通过实际PID／命令核验，见[恢复核验](interruption_recovery_verification.json)。[14项恢复框架测试](harness_recovery_tests.log)包含原8项与新增6项缓存校验，不是14个新测试。研究进程采用独立会话启动，未安装系统服务；后续仍要求完整采集／分类／归档和实现散列通过，才进入原生金融评估。历史中止记录、负结果和未知状态均保留。

[advance_when_ready.py](advance_when_ready.py)已启动等待任务，冻结实现哈希，逐次核实采集和分类的实际PID／命令。全部完整输入就绪后，使用独立子进程依次构建输入、做原生因子诊断、执行6个账户并核对结果。遇到来源拒绝、进程持续消失、实现漂移、资源不足或执行失败则停止，不把部分账户当成功。状态在[pipeline_progress.json](runtime/pipeline_progress.json)。当前仍是等待状态，尚无新增金融评估结果。

本批不增加分红或公司行动数据采集，不改原收益口径，不下单、不部署、不改运行服务。历史窗口已在多个假设中重复使用，后续结果也不能称独立样本外。

等待期间另做了[资产增长来源去重](asset_growth_source_deduplication.json)：`fund_asset_growth`在fundamental zoo已存在，不能因core列表没有它就视为新因子。复核美股投资／质量、港股年度质量两批各16个实际成功原生账户和初始bench，原失败结论均保留，不重新调整方向／权重。2026-11-05旧财务研究的54.26%是累计收益，年化12.29%、回撤33.04%，且采用独立ReplayLedger；其旧“原生”措辞不能替代当前要求的工具生命周期／实际backtest／SQLitebench证据。本次不改旧封存文件、不增加新因子或新账户，也不将不同资金、窗口和收益口径的旧数值当作当前达标候选。
