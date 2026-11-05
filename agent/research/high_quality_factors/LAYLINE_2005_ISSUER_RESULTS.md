# 2005 年发行人观察：数据质量与身份限制

本研究对已有候选集的 **713 条标签×信号月份记录**进行数据质量检查；这些记录来自 123 个源标签，不代表 713 只证券。结果仅是申报中出现的 ticker 与发行人 CIK 的观察，**不能验证股票或股权类别的永久身份，不能作为交易或因子回测准入依据**。未计算收益或因子经济表现。

## 数据和可复现性

[Layline Insider Trading Dataset 版本 430.0](https://doi.org/10.7910/DVN/VH6GVH) 是 Balogh 基于 SEC 内部人申报构建的事后整理数据；版本发布于 2026-05-21，数据许可为 CC BY 4.0。来源和方法见[作者论文](https://www.nature.com/articles/s41597-023-02147-6)。固定数据文件 `lit_submission.zip` 可从 [Harvard Dataverse 文件 13148285](https://dataverse.harvard.edu/api/access/datafile/13148285) 下载，887,601,633 字节，SHA-256 `84a9a5e3830af113806d80cb79758d014f1b4acbc6c94f3bb797baf667c12897`；发布者 MD5 `79045477a390a95cc5b5749f5a82df59`。固定版本的元数据在 [Dataverse API](https://dataverse.harvard.edu/api/datasets/:persistentId/versions/430.0?persistentId=doi:10.7910/DVN/VH6GVH)。完整 ZIP、元数据和逐条明细放在 Git 忽略目录 `data/layline_insider_v430/`，不将大体积第三方数据提交到仓库。

压缩包内的 `lit_submission.csv` 通过流式读取扫描 10,479,716 行，没有写出完整解压文件；2004–2005 年且 ticker 属于候选集的原始记录为 38,994 行。`lit_submission_errors.csv` 包含 130 条错误记录，accession 年份编码为 2004、2005 的分别有 2、1 条；年份编码并不等同于实际申报日期，因此不能断定这些错误与候选无关。没有匹配只能表示该来源和规则下未观察到可用记录，不能证明发行人不存在。

2026 年快照是事后汇编，即使其 filingDate 与 acceptanceDatetime 显示在信号日前，也不能证明当时数据版本与传播可用性。日期筛选不把无时区的 acceptanceDatetime 假定为 UTC。SEC 指出申报日期可以发生事后更正，`DATE AS OF CHANGE` 是更改日期，见 [SEC Webmaster FAQ](https://www.sec.gov/files/about/webmaster-faq.htm)。特别是变更日与申报日相同也不能证明从未更正。发行人 CIK 不等于证券或股权类别，ticker 可复用，来源作者也提示 ticker 本身未经完全验证。

## 规则、结果与事后分析层次

候选和 12 个月回看窗口固定为 `[信号日减 12 个月, 信号日)`；保留同日、未来、日期冲突及所有其他排除理由。最初协议在检查源 schema 和两条非候选示例后、看到候选结果前固定为审计版；[初稿重建](LAYLINE_2005_ISSUER_INITIAL_PROTOCOL.md)和[最终主协议](LAYLINE_2005_ISSUER_PROTOCOL.md)均保留，并非声称初稿是独立时间戳预注册。首轮扫描因重复元数据冲突失败并保留记录，随后整组排除冲突并重新运行，同一候选集合和窗口不变。

| 层次 | ONE：观察到一个发行人 | MULTIPLE：多个发行人 | NONE：无被接受的发行人观察 |
|---|---:|---:|---:|
| 原主协议 | 0 | 0 | 713 |
| 事后 URL / filer 差异敏感性 | 386 | 7 | 320 |
| 再事后允许同日变更敏感性 | 673 | 8 | 32 |

主协议把任何非空 `dateOfFilingDateChange` 排除，同一 accession 等关键字段的重复元数据冲突也整组排除。19,475 个去重组中 19,474 个被判冲突，独立复核发现这些冲突的记录差异均为 SEC URL；这并不表示没有申报。713 条 NONE 中 681 条有被排除观察，主结果只是严格规则下没有可接受的观察。

[URL 敏感性协议](LAYLINE_2005_URL_SENSITIVITY_PROTOCOL.md)是在看到主结果后制定的：仅允许 URL / filer 差异，须逐个验证所有版本的 SEC URL 路径、filer CIK 和 accession 一致，其他时间、ticker、CIK、发行人名称等实质字段冲突时整组保留为未知。该口径接受 7,175 个 accession 组；386 个 ONE 中 384 个、320 个 NONE 中 288 个同时还有被排除观察。窗口及任何非空变更日期均排除的规则没有改变。仅检查了候选 ticker 行，未检验候选集外其他 ticker 的关联组。

原始候选行中 24,632 条变更日期非空，其中 24,614 条与 filingDate 相同、18 条不同；原协议一律排除。为解释覆盖缺口，在看到上述结果后固定[同日敏感性协议](LAYLINE_2005_SAME_DAY_CHANGE_PROTOCOL.md)：只有已通过其余全部检查、排除原因仅为变更日期、且全部版本的变更日期等于 filingDate 的组才被额外纳入。该分析增加 12,291 个组，另有 9 个组仍为未知；673 个 ONE 中仍有 10 条同时存在被排除观察。该放宽分析不改变主结果，也不能证明同日记录未被更正或当年可获得。

## 与价格对照的描述性交集

在完成上述分析、看到数据质量结果后，单独固定[交集协议](LAYLINE_HF_CMU_INTERSECTION_PROTOCOL.md)，用已验哈的 HF / CMU 价格对照与同日敏感性结果按信号日、源标签和候选 ticker 一对一连接。价格一致指既定口径下差额不超过 1% 或 0.01 美元；这是两套历史数据的数值比较，不能证明交易成交、调整口径相同或数据源独立。

| 发行人观察（同日放宽口径） | 价格一致 | 价格不一致 | CMU 文件缺失 | CMU 日期缺失 |
|---|---:|---:|---:|---:|
| ONE，放宽规则下无被排除行 | 548 | 8 | 75 | 32 |
| ONE，放宽规则下仍有被排除行 | 8 | 0 | 2 | 0 |
| MULTIPLE | 8 | 0 | 0 | 0 |
| NONE | 31 | 0 | 0 | 1 |

**548 是标签×月份记录，不是证券数量。**“放宽规则下无被排除行”仅描述该规则的筛选结果，并不表示不存在其他不确定性；原始时点版本、ticker 复用、证券级标识、历史成分和成交价格仍未解决。交集不能作为证券身份验证或可投资股票池。事后结果曾采用易误解的标签，初版协议、脚本、收据均保留；最终名称只更改表述，计算不变。

## 收据、独立复核和运行

- 主口径：[汇总收据](LAYLINE_2005_ISSUER_RECEIPT.json)，完整明细 `data/layline_insider_v430/primary_full_receipt.json` SHA-256 `be3b07d9f6cb08c47a3b23a0d789e0efb0ff2a48a3e9af74b1c00d3f2b976502`。
- URL 敏感性：[汇总收据](LAYLINE_2005_URL_SENSITIVITY_RECEIPT.json)，完整明细 `data/layline_insider_v430/url_sensitivity_full_receipt.json` SHA-256 `10673fcc5ed25ea54a360259bb0ba4e463bc225ac6498cac3f2c49d02d451865`。
- 同日敏感性：[汇总收据](LAYLINE_2005_SAME_DAY_CHANGE_RECEIPT.json)，完整明细 `data/layline_insider_v430/same_day_sensitivity_full_receipt.json` SHA-256 `2b9e4693a6f7b7ccd8102b4da9f04310c81dbe724f350099aa01354e5c0624d7`。
- 交集：[汇总收据](LAYLINE_HF_CMU_INTERSECTION_RECEIPT.json)，逐对明细 `data/layline_insider_v430/intersection_pairs.json` SHA-256 `3872de49c287c4a58158095bb658d555235c1ab99f785e501a868dea27987fbc`。收据绑定来源、协议、代码及输入哈希。

独立复核者重新流式读取源数据，逐组检查 URL / filer / accession、CIK、名称和时间，并独立重建全部 713 对 URL、同日分类和交集，结果一致。代码和针对时间边界、冲突整组排除及连接键的测试均为新增文件。全量扫描有较高内存占用，应避免并发扫描。运行入口和参数列于各脚本 `--help`；如需复现，先按对应协议取得哈希一致的原始 ZIP、元数据和前置收据，再顺序运行主扫描、URL 敏感性、同日敏感性、交集。
