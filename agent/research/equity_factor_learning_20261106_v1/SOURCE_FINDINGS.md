# 源码与定义核对

以下是当前固定版本的实际观察，不是对所有版本的判断。来源文件及散列见`repo_manifest.json`；不执行第三方代码。

| 来源 | 实际观察 | 后续处理 |
|---|---|---|
| QuantRocket QMOM | Introduction写市值筛选，Part1明确说明用成交额代理；qmom.py实际90日成交额前60%。正收益天数使用252日、包含最近月，动量排除22日；不能默认两者窗口相同 | 以固定源码描述该教学实现；不称Alpha Architect当前产品精确复现 |
| QuantRocket QMOM | 月底日历标签`Q-NOV`，目标权重shift一次，收益计算positions再shift一次；为次日收盘入场后赚取收益 | 移植到原生引擎时保留信号与成交时间，不能改成同日收盘成交后仍赚当天收益；现代pandas别名需兼容但不能改时序 |
| QuantRocket QMOM | README依赖qval股票池准备和Sharadar；本仓库并非独立下载即可复现 | 补齐历史股票池来源；不可用当前存活NYSE名单 |
| QC SUE | numerator使用最新EPS与12个月前EPS；std代码从36个月快照每3月采样，含当前差值，`np.std`默认ddof=0；未显式检查零方差 | 不能把该实现写成“过去8次真实公告”或偷偷改成OpenSourceAP去漂移定义；修复数值问题与来源变体分开记录 |
| QC SUE | 引言与结论Sharpe比较不一致 | 不以页面指标断言获胜，需保存真实运行配置/结果才能确认 |
| QC Piotroski | 旧页面使用three_months对one_year/twelve_months，并非年度t与t−1；旧权重为行业等权，旧过滤不含便宜股 | 作者2025-11回复才声明年度数据、财政年后5月、前20%账面市值比、F8/9等权；该回复不是完整修正版源码 |
| OpenSourceAP ShareIss1Y | SignalDoc写`shrout/cfacshr`；Python实际`shrout*cfacshr`后取t−6与t−18月增长 | 元数据与实现冲突，未裁定原文正确实现；需查CRSP字段定义和上游对照，不能机械抄描述 |
| OpenSourceAP Accruals | SignalDoc简写没有完整反映源码嵌套负号与折旧dp；Python包含减折旧，并对税应付款缺失填0 | 若实现必须逐式绑定代码/原文；元数据只作索引 |
| OpenSourceAP PayoutYield | 元数据说排除ceq<=0；代码允许ceq缺失；NetPayoutYield代码则要求正且非缺失ceq | 两者金融样本过滤不同；不能默认为相同输入集合 |
| OpenSourceAP Mom12m | 原有ret缺失先填0，然后构造11个日历月滞后；它使用月收益，不是固定252日收盘比 | 数据缺失规则及月/日定义会影响信号；本地缺失保护与原文复现要分别说明 |
| OpenSourceAP High52 | 分母包含当月在内的12个日历月日收盘最高价，先做拆股调整；不是252日盘中high，也不含分红再投资 | 按正确价格单位和月窗构造，与本地“总回报创新高”分开 |
| 恒生HSQGLV | 取得的官方PDF实际为Jun2026 v1.2；搜索摘要仍显示Feb2023 v1.1 | 以本次文件为准并保存版本。改动历史明确涉及生效日期/调仓时点，历史复现要选定规则版本 |
| 恒生HSQGLV | 个别缺因子z=0、全缺不合资格；负平均权益ROE=-3、零债务CFD取最大z；金融仅用两因子 | 这些是原方案规则，不随结果改成有利的样本删除。指数市值权重/现金分红处理与整手账户要分别建模 |
| AQR integrated | 论文使用相同风险/风格预算对比组合方法；3.6%和2.5%为年化平均超额回报，不是净CAGR | 不拿该差额和本地全账户年化直接排名，不把等权打分称为复现完整AQR优化器 |
| Novy-Marx2015 | SUE使用EPSPXQ和公告日期RDQ；CAR3覆盖公告前一日至后一日；研究有多空和控制变量 | 申报日不是公告日；CAR3必须在窗口结束后才可交易；将论文论断降为待检验长仓假设 |

下载失败同样保留：Alpha Architect两个请求403、global-q请求400、原Conservative论文入口及镜像403；GitHub API限流后使用只读git获取版本/树并从固定raw地址取文件。没有把失败网页声明为已完整阅读。视频只读发布方章节和简介，YouTube读取被限流，没有完整观看/字幕结论。
