# 公开数据补充：2026-11-04

已按 GitHub 优先、公开网络直接下载的顺序取得新数据，并整理可直接读取的补充表。
**尚未全部补齐，也未将候选价格接入正式账户回放。** 原始研究数据保留不变。

## 本次实际取得的数据

| 数据包 | 本地结果 | 对原缺口的贡献 |
| --- | --- | --- |
| [Johnbrick S&P 500 GitHub release](https://github.com/Johnbrick123/sp500-data/releases/tag/data) | 8 个 release 文件；行情表 12,297,920 行，价格文件约 235.5 MB；全部匹配 GitHub 发布的 SHA-256 | 比旧包净增 3,976 行，包括 OKTA 历史和两个新交易日；未修复原 5,383 个开盘缺口或 659 个端点缺口 |
| [GitHub Azure 数据项目](https://github.com/cheukhin1024/Financial-Data-Project-in-Azure/tree/abe3776d3cdd3b6a193069726d843245e1afa88a) 的公开价格文件 | 89 个完整 30 分钟文件，175,962,282 字节，3,209,328 条记录 | 找到 1,171 个缺口对应的唯一正数 09:30 候选记录；已导出 Parquet/CSV |
| 同一公开库的行动文件 | 48 个文件：33 个分红文件（1,307 行）、13 个拆股文件（18 行）、2 个指数变更文件 | 补充原始事件候选；证券身份、日期语义及实际支付时间尚未验证 |
| [pitindex GitHub 固定版本](https://github.com/arielNacamulli/pitindex/tree/2df030e5c9be7c83cf4b28c3d8597d74d274757e) | 199,742 字节 ZIP；3,516 条指数变更、36 条改名记录；CRC/SHA-256 已核验 | 历史成员与名称映射线索，不能直接替代永久证券身份 |
| 并购与停止交易证据 | INFO、CTXS、DRE、TWTR 四个样本外缺口的结构化说明；CTXS Nasdaq 原始通知已下载 | 解释这四个日期为何不应补造旧股票开盘价；其余 SEC/OCC 原件下载 403 已保留失败记录 |

## 直接使用的文件

- [补充价格 Parquet](../data/public_backfill_20261104/price_sources/azure_0930_gap_candidates.parquet)
  / [CSV](../data/public_backfill_20261104/price_sources/azure_0930_gap_candidates.csv)：
  每行包括原目标标签、来源标签、日期、OHLCV、来源 URL/SHA-256、复权口径、身份及准入状态。
- [全部 5,383 个开盘缺口状态表](../data/public_backfill_20261104/coverage_status.csv)：
  每个原缺口的候选文件、是否找到 09:30 记录及事件解释。
- [原始开盘缺口清单](../data/public_backfill_20261104/inventory/missing_open_pairs.csv)
  / [端点缺口清单](../data/public_backfill_20261104/inventory/missing_endpoint_pairs.csv)：
  从原固定数据重新计算，逐年与旧审计一致。659 个不完整信号对包含 676 个缺失端点观测。
- [下载与验证总目录](DATA_CATALOG.json)：入口、数量、来源收据及剩余要求。
- [价格下载详情](AZURE_PRICE_BACKFILL.md) / [身份与公司行动详情](identity_sources/README.md)。

原始价格文件在 `../data/public_backfill_20261104/price_sources/30min/`，
新 GitHub release 在 `../data/public_backfill_20261104/johnbrick/`。
原始外部数据均保持 Git 忽略，未重新发布。

## 尚未解决的缺口

原 5,383 个开盘缺口中，1,171 个有来源价格候选；仍有 **4,212 个没有正数
09:30 候选**，其中 3,143 个没有匹配文件，1,069 个有候选文件但无相应记录。
这不是成交率，也不是证券身份已验证的覆盖率。4 个并购/停牌解释包含在后一组，
它们仍保留在原清单中。659 个信号端点缺口未自动填补；部分缺口可能位于实际上市前。

价格文件是供应商所述的拆股、分红复权价。文件名去除 `-YYYYMM` 并查找
`-DELISTED` 仅用于发现候选，不能证明历史证券身份。[FirstRate FAQ](https://firstratedata.com/about/FAQ)
说明时间戳为条形开始时间，但这不能认证第三方旧镜像；[供应商说明](https://firstratedata.com/a/6/intraday-data)
也指出分钟条形的开盘可能不同于交易所官方开盘。因此不把这些复权分钟价覆盖到原始可成交开盘价列。
永久身份、未经复权的价格、完整退市对价及现金/股票到账时间、历史可得时间仍待补充。
本次没有计算策略收益或启动交易。

## 复核

每个下载文件留有 SHA-256；Azure 价格下载还核对列表 ETag 与字节长度。
补充价格表用独立的标准库 CSV 扫描重新构建，核对每个导出键及 OHLCV。
这些检查证明提取与文件一致，不证明供应商真实性或回测准入。

在具有既有研究依赖的 Python 环境中，从仓库根目录可复核：

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/public_backfill_20261104/export_gap_inventory.py
python agent/research/high_quality_factors/public_backfill_20261104/audit_release.py
python agent/research/high_quality_factors/public_backfill_20261104/verify_release_additions.py
python agent/research/high_quality_factors/public_backfill_20261104/verify_azure_exports.py
python agent/research/high_quality_factors/public_backfill_20261104/identity_sources/profile_identity.py
python agent/research/high_quality_factors/public_backfill_20261104/build_catalog.py
```
