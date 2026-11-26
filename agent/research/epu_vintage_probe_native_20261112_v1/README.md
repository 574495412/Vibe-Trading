# 新闻政策不确定性：历史版本来源探测

找到可下载的ALFRED美国日度EPU历史版本。小样本为2023年3月1—29日、截至2023-03-30和2023-04-30的两个版本：29个观察值全部有修订。该探测没有计算策略、因子或收益；其用途是确认不能直接用今天的历史序列替代当时版本。

[Baker/Bloom/Davis官方方法页面](https://www.policyuncertainty.com/us_monthly.html)介绍日度指数使用NewsBank美国报纸中的经济、政策和不确定性关键词共现频率，并明确每天更新前30日数据。日度样本覆盖更广的报纸，不能称为月度10家报纸指数。官方页面的实际HTTP200、19,481字节及哈希保存在[source_receipts.json](source_receipts.json)。没有重建原始新闻计数，也没有把指数解释成某只公司的利空情绪。

[ALFRED下载说明](https://alfred.stlouisfed.org/help/downloaddata)区分观察日期与历史版本日期。[公开下载表单](https://alfred.stlouisfed.org/series/downloaddata?seid=USEPUINDXD)实际返回原始ZIP，内含README和两列具名版本CSV；README列示美国日度USEPUINDXD、Index、Daily 7-Day、NSA及两个指定版本。原始字节、来源路径和表单选项保存在[browser_download_receipt.json](browser_download_receipt.json)；没有虚构成功的原生GET回执。

本机直连ALFRED序列页及下载表单先后读取超时，没有取得HTTP响应；第三个计划FRED GET没有执行。改用同一官方公开表单的后台浏览器下载成功，没有身份轮换、认证访问或限制响应后的重试。首次本地ZIP查看使用了无效编码名utf8-sig，在原始文件字节相同的前提下改为utf-8-sig；两类输入工程失败均在[结果](results.json)中保留。

随后另建[完整原生研究](../us_epu_vintage_native_20261112_v1/README.md)，先冻结假设和42个决策前的版本计划，再下载完整历史版本。这里的小样本不计入新账户、bench、Registry因子或有效因子数量。没有收益结论、订单、部署或服务变更。
