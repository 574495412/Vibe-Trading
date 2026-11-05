# Azure 历史价格补充：实际文件与候选记录

本批通过 GitHub 项目找到可匿名读取的 Azure 数据容器，直接下载缺口相关
历史文件。原始文件、可读取的 Parquet/CSV 与逐文件哈希均在本地保存；
补充记录仍是 **未验证证券身份的调整价候选**，没有写入正式账户或改写旧价格。

## 来源与文件含义

发现入口是
[Financial-Data-Project-in-Azure 的固定提交](https://github.com/cheukhin1024/Financial-Data-Project-in-Azure/tree/abe3776d3cdd3b6a193069726d843245e1afa88a)。
README 中 SFTP 服务已停止，但其公开匿名 HTTPS blob 容器实际可读，
无需账户、密钥或邮件邀请。本批仅使用匿名 HTTP GET。

容器 `FirstRate30min/` 的完整列表有 920 个文件，约 2.84 GB。
按旧版 S&P 500 数据的 2005–2025 月末下一交易日 **5,383 个缺口对**
定向选择，下载 89 个文件、175,962,282 字节，避免下载整库。
使用 `If-Match` 绑定列表里的 ETag，下载后核对字节数并计算 SHA-256；
复跑默认离线核验已有文件。

来源文件 README 表示这是 FirstRate Data 的分红与拆股调整行情。
[供应商当前 FAQ](https://firstratedata.com/about/FAQ)说明时间戳是 bar 开始、
时区是美国东部时间，并说明 30 分钟数据由分钟行情聚合。
当前文档不能独立认证这一旧镜像；`09:30` bar 的 open 是区间内首笔价格，
不证明它是交易所开盘竞价价或可成交价格。
[供应商的日内数据说明](https://firstratedata.com/a/6/intraday-data)也区分日内
首笔与官方日线开盘。原始文件中的 09:30 缺失时不拿稍后的首根替代。

## 本批核验结果

89 个文件全部下载完成，没有下载失败；共 **3,209,328 条** 30 分钟记录，
整体时间范围是 2004-01-02 至 2022-04-29。逐文件时间戳重复为 0，发现
1 条无效开盘值，该条没有进入导出候选表。

| 旧缺口的本次候选覆盖结果 | 标签 × 下一交易日数 |
|---|---:|
| 有唯一正数 09:30 候选 | 1,171 |
| 有候选文件，但没有有效 09:30 bar | 1,069 |
| 没有候选文件 | 3,143 |
| 合计 | 5,383 |

因此本次找到候选数据的缺口为 1,171 对，尚未找到候选的为 **4,212 对**。
导出表有 **1,171 行、46 个目标标签**，覆盖 2005-02-01 至 2016-09-01；
其中 2005 年对应 197 对。没有证券身份核验通过的记录，正式可成交开盘价
缺口不能按这些候选数直接减少。本批没有补到 2022 年的 4 个缺口。

## 输出与复算

- `data/public_backfill_20261104/price_sources/30min/`：完整源文件及下载收据。
- `data/public_backfill_20261104/price_sources/azure_0930_gap_candidates.parquet`：
  直接读取的候选记录；另有同内容 CSV。
- `AZURE_PRICE_BACKFILL_RECEIPT.json`：每个旧缺口的全部候选文件、分类、
  每年计数、逐文件范围、SHA-256 与源 URL。
- `AZURE_PRICE_CANDIDATE_EXPORT.json`：候选表的行数、覆盖范围和输出哈希。

候选表包含目标标签、源标签、交易日、原始时间戳、OHLCV、源文件与哈希、
调整口径、身份状态和成交状态。目标标签尾部 `-YYYYMM` 的移除以及源文件
`-DELISTED` 的选择，仅用于找资料，明确保留为 `UNVERIFIED_LABEL_HEURISTIC`。
同一目标有多个候选时全部保留，不能因为只有一个候选有正数就认定其身份。

从项目根目录使用已有研究环境复算：

```sh
PYTHONPATH=agent /tmp/vibe-factor-repro-20261103/bin/python agent/research/high_quality_factors/public_backfill_20261104/azure_price_backfill.py
PYTHONPATH=agent /tmp/vibe-factor-repro-20261103/bin/python agent/research/high_quality_factors/public_backfill_20261104/export_azure_price_candidates.py
```

新机器如需获取缺失文件，在第一条命令加 `--download`，并保留本批固定列表。
源 blob 后续改变会导致 ETag 核验失败，不会静默更新本批输入。

## 仍缺什么

这批文件可供检查缺失历史行情，尚不能直接替代未调整成交价。永久证券身份、
完整公司行动、退市结算、当时数据可得性以及原始开盘成交口径仍须分别核实。
供应商的[许可页面](https://firstratedata.com/about/license)限制原始数据分发；
第三方公开镜像是否取得转授权没有独立证据。因此原始文件和逐行补充表均留在
Git 忽略目录，本批仅在本地处理，不提交或再分发原始行情。未计算因子收益。
