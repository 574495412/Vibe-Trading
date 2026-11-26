# 因子动量来源审查：方法尚未准入

候选来源为 Ehsani 与 Linnainmaa 的 *Factor Momentum and the Momentum Factor*（Journal of Finance，2022，DOI 10.1111/jofi.13131）。出版社摘要已核实，存在作者提供的复现代码链接，但本次未取得可审计的全文及代码，不能据摘要自行补写规则后称作原方法复现。

本次访问记录：出版社摘要页可读；其 `jofi13131-sup-0002-ReplicationCode.zip` 返回 HTTP 403；NBER 工作论文 PDF 返回 HTTP 403；作者 `https://jlinnainmaa.com/publications.html` 在网页工具返回 502，在本地默认 TLS 验证下因证书主机名不匹配失败。没有关闭 TLS 验证、执行远程代码或导入第三方复现。

已查阅的官方本地组合接口 `src.quantlib.combination.combine_factors` 支持按日期传入显式权重，且要求当前权重仅使用之前已实现的标签。现有 Alpha158 输入缓存覆盖 2021-01 至 2026-08，共 68 个决策月、495 股，但缓存存在不等于已经满足本候选的来源、组件、因子收益和预热期合同。旧 Ridge 和 XGBoost 失败保持原结论。

本轮没有冻结未经核实的 12 月/跳月/符号/权重规则，没有新增组合、Registry 定义、factor_analysis、账户、bench 或收益结论。状态为 **METHOD_NOT_ADMITTED_SOURCE_UNAVAILABLE**；不是因子失效，也不是研究目标达标。

公开来源：[出版社](https://doi.org/10.1111/jofi.13131)、[NBER 目录](https://www.nber.org/papers/w25551)、[作者研究目录](https://sites.google.com/view/sehsani/research)。来源摘要和本地接口检查仅用于方法准入，未用来选择经济结果。
