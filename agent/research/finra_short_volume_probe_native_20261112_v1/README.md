# FINRA 场外卖空成交数据：来源与口径探测

本批完成两个公开日档的原生格式准入：2023-03-30有9,749行、2026-08-28有12,223行，日期、记录数尾行、唯一符号、数值和设施范围均通过。这里只检查来源，没有股票收益、factor_analysis或账户回测。后续完整研究位于[原生流量研究](../finra_short_volume_native_20261112_v1/README.md)。

依据[FINRA日档说明](https://www.finra.org/finra-data/browse-catalog/short-sale-volume-data/daily-short-sale-volume-files)，使用Consolidated NMS的TRF/ADF合并文件，避免再把单设施重复相加；它不含全部交易所成交，也不等于未平仓空头或持仓变化。[官方区别说明](https://syndication.finra.org/content/short-interest-what-it-what-it-not)。

公开web文本中的[文件布局](https://www.finra.org/sites/default/files/2021-07/DailyShortSaleVolumeFileLayout.pdf)表明ShortVolume已经包括short-exempt，因此不能再加ShortExemptVolume。旧布局列整数，而2026年实物日档有小数；[2026-01-14通知](https://www.finra.org/sites/default/files/2026-01/Trade-Reporting-Notice-20260114.pdf)说明NMS小数股申报自2026-02-23生效，最多六位小数。本地解析保留实际数值，不截成整数。

本机取得布局URL时返回HTTP403，原始响应保存在ignored runtime中，虽然请求名为layout.pdf，**该响应不是原始PDF**。没有重试、轮换身份、宣称原生PDF读取成功或认证视觉检查；两份方法文件仅作web文本复核。[方法复核](methodology_review.json)和[原始访问回执](source_receipts.json)保留边界。之后取得的是FINRA公开页面明确链接的CDN成交数据资源，不是受限PDF的替代主机。

[数据访问回执](dataset_receipts.json)保留HTTP200、原始字节、实际SHA256及路径。合并文件按符号逐日聚合；类别符号BRK/B与报价代码BRK-B的差异、SQ／XYZ的历史名称差异，没有未经证据归并。代码不匹配或缺行须保留未知，不能填成零卖空。当前捕获也不证明当年的首次发布及修订版本。

[结果](results.json) · [证据清单](evidence_manifest.json)。没有账户、bench、订单或部署结论。
