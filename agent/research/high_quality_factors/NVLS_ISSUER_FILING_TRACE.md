# NVLS/NVSL 发行人冲突：2004 年申报记录追溯

此检查于 2026-11-03 在既有 713/548 条结果和 NVLS 冲突已知后进行；
仅为事后数据质量调查，不改变候选、因子、价格、准入或账户。

Layline 原始压缩包 `lit_submission.zip`（SHA-256
`84a9a5e3830af113806d80cb79758d014f1b4acbc6c94f3bb797baf667c12897`）
中，以下 11 个不同 accession 共出现 22 行：每个 accession 一行以发行人
CIK 为 filer，另一行以申报人 CIK 为 filer。两行代表相同 accession，
不是两个独立申报。直接解压搜索 CSV 的结果及本地派生复核快照
`/tmp/vibe_layline_2004_2005_review_with_names.parquet`（SHA-256
`85cb9190db12f6247bb3d84fb6a0fa1f990601b2d8d9cf290e27dd9fe934135b`）
一致。这 22 行的 Layline 字段都是 `type=3`、`filingDate=20040812`、
`issuerCik=0001293413`、`issuerName=Naugatuck Valley Financial Corp`、
`issuerTradingSymbol=NVLS`。以下链接是数据包中以发行人 CIK 表示的
原始 URL，**并未成功访问或确认该 URL 所指原始申报内容**。

| Accession | Layline 记录的 acceptanceDatetime | Layline 原始 URL |
|---|---|---|
| 0000909654-04-002118 | 20040812170034 | [SEC 路径](https://www.sec.gov/Archives/edgar/data/1293413/000090965404002118) |
| 0000909654-04-002119 | 20040812170033 | [SEC 路径](https://www.sec.gov/Archives/edgar/data/1293413/000090965404002119) |
| 0000909654-04-002120 | 20040812170034 | [SEC 路径](https://www.sec.gov/Archives/edgar/data/1293413/000090965404002120) |
| 0000909654-04-002121 | 20040812170042 | [SEC 路径](https://www.sec.gov/Archives/edgar/data/1293413/000090965404002121) |
| 0000909654-04-002122 | 20040812170043 | [SEC 路径](https://www.sec.gov/Archives/edgar/data/1293413/000090965404002122) |
| 0000909654-04-002123 | 20040812170040 | [SEC 路径](https://www.sec.gov/Archives/edgar/data/1293413/000090965404002123) |
| 0000909654-04-002124 | 20040812170049 | [SEC 路径](https://www.sec.gov/Archives/edgar/data/1293413/000090965404002124) |
| 0000909654-04-002125 | 20040812170050 | [SEC 路径](https://www.sec.gov/Archives/edgar/data/1293413/000090965404002125) |
| 0000909654-04-002126 | 20040812170050 | [SEC 路径](https://www.sec.gov/Archives/edgar/data/1293413/000090965404002126) |
| 0000909654-04-002127 | 20040812170051 | [SEC 路径](https://www.sec.gov/Archives/edgar/data/1293413/000090965404002127) |
| 0000909654-04-002128 | 20040812170327 | [SEC 路径](https://www.sec.gov/Archives/edgar/data/1293413/000090965404002128) |

这些时间是数据包字段，不是已独立验证的即时公开时间。尝试访问最后
一条对应的发行人和申报人 SEC 目录、index 页面及完整提交文本，网页
工具均报告不可访问，故无法独立验证 Form 3 原件是否真的填写 NVLS、
是否有修订、或者错误是在申报时还是数据处理时产生。

可访问的独立 SEC 材料提供了相反方向的明确线索：Naugatuck 的
[2004 年 8 月 12 日招股书](https://www.sec.gov/Archives/edgar/data/1293413/000095014404008518/z89544e424b3.htm)
称其**已申请**以 `NVSL` 上市；申请不代表当天已经上市或成交。
Novellus 的 [2001 财年 10-K](https://www.sec.gov/Archives/edgar/data/836106/000089161802001338/f79935e10-k405.htm)
称其普通股代码为 `NVLS`。另有 SEC 保存的
[2005-08-09 Nasdaq 名录](https://www.sec.gov/files/rules/other/nasdaqllcf1a4_5/n_secur2005.pdf)
网页提取将 `NVLS` 列为 Novellus、`NVSL` 列为 Naugatuck；原 PDF 下载
403、对应页的视觉核验未完成，其公开日期也未核实，见
`NASDAQ_20050809_BLOCKED.md`。

2004 年文件日期和 Layline 的申报日期均早于 2005 年信号，但仅凭
文件日期不能推断每条信息的精确公开时刻、当时数据商版本或策略可用性。
2005 名录的事后检视更不能回灌为历史筛选规则。上述材料支持继续
调查字符位置颠倒和数据来源冲突，但不能证明哪个源的字段错误，也不能
识别两套行情的永久证券 ID、股权类别、价格或成交条件。所有原始
冲突记录保留，证券级映射仍为 UNKNOWN。
