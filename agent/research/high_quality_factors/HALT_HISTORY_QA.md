# 逐标的停牌历史：数据质量收据（仅研究）

结论：可以公开下载 2019–2025 年逐事件历史并用于事后核查；所检快照不足以证明当年的实时可得性、完整证券覆盖、有效成交或可执行回测。以下是候选事件键的档案质量检查，不是因子回测。

## 来源与固定版本

- [Quant-Lodge/ticker-reference-data，固定提交 8344d84c753753af9594e6018950b16635a66907](https://github.com/Quant-Lodge/ticker-reference-data/tree/8344d84c753753af9594e6018950b16635a66907/history/halts) 的 7 个 CSV，下载于 2026-11-02 UTC。项目称汇总交易所来源、`halt_date` / `halt_time` 为纽约当地时间；其说明称历史起点为 2019-02-22、标的名称及标准化 symbol 可能采用较新的映射、旧年份仍可能修订。这些是供应者声明，尚未验证完整性。
- [Nasdaq 历史 RSS 查询说明](https://classic.nasdaqtrader.com/snippets/tradehaltaccordion.html) 使用起始停牌日期查询，而跨日停牌只记第一天。[服务说明](https://www.nasdaqtrader.com/Trader.aspx?id=TradeHaltRSS)要求查询不快于每分钟一次。2026-11-02 UTC 手动下载了一次 [2023-03-10 查询](https://www.nasdaqtrader.com/rss.aspx?feed=tradehalts&haltdate=03102023)，响应 75 条；频道 `pubDate` 为 2026-11-02 16:48:01 GMT。`item pubDate` 只有日期编码性质，不能当成该事件当年的实际接收或首次发布时间。查询结果可被修订，不是不可变历史时点快照。
- 各源具体 SHA-256、数据剖析结果及 SIVB 字段列于 [HALT_HISTORY_QA_RECEIPT.json](HALT_HISTORY_QA_RECEIPT.json)。已下载原始文件只保存在被 Git 忽略的本地 `data/quant_lodge_halts_8344d84/`，不将原始第三方数据打包进代码。

## 覆盖和质量

按 `(大写去首尾空格的 symbol, halt_date, halt_time)` 秒级作为候选键，不按 symbol/date 合并多次停牌。结果为当前快照行数，不是全部真实事件数或上市股票覆盖率。

| 年份 | 事件行 / 候选唯一键 | 缺恢复成交时间 | 恢复日期晚于停牌日期 |
|---|---:|---:|---:|
| 2019 | 1,212 | 74 | 43 |
| 2020 | 14,895 | 195 | 82 |
| 2021 | 5,595 | 179 | 38 |
| 2022 | 6,834 | 312 | 58 |
| 2023 | 9,175 | 458 | 209 |
| 2024 | 10,529 | 483 | 647 |
| 2025 | 12,370 | 364 | 689 |
| 合计 | 60,610 | 2,065 | 1,766 |

7 年候选键均无重复；停牌日期和时间均可解析且归属分区年份，symbol 均非空；无显式毫秒字段值。未检查同日恢复时间是否早于停牌时间，候选键没有纳入永久证券身份或来源版本，不证明跨源识别正确。上述 2,065 条空值为未知，不自动表示永不恢复；1,766 为字段显示跨日，并不验证这些时间真实发生。源内多数 `fuentes` 标为 `nyse`，2023 年另有 1 条为 `cboe`；因此不能把这个下载包说成我们已经独立核实的 Nasdaq/NYSE/Cboe 全量三源完整交叉校验。未查询历史每个交易日，空日也无法断言无事件；2019-02-22 之前及供应者范围外不可得。

全部 60,610 条 `ingested_at` 晚于各自的停牌日期，具体集中于 2026-08-08 和 2026-08-11，且没有时区标识。它们说明该文件的后验入库记录，不能证明历史实时发布日期、先知时间或当时是否可购买交易；重命名后的 symbol 和事后填入的恢复字段均有时间穿越风险。

## SIVB：不同记录不能直接等同

- Quant-Lodge 对 SIVB 记录 2023-03-10 08:35:18（纽约当地时间），原因码 `T1`，`fuentes=nyse`，恢复日期/成交时间空，`ingested_at=2026-08-08T04:28:24`。
- [Nasdaq 当日公告](https://ir.nasdaq.com/news-releases/news-release-details/nasdaq-halts-svb-financial-group)给出相同停牌时刻。当前的 Nasdaq 历史 RSS 同样有该停牌起始时间，但原因码为 `D`，恢复字段显示 2023-03-28 00:00:01。Nasdaq [代码表](https://www.nasdaqtrader.com/Trader.aspx?id=TradeHaltCodes)将 `D` 定义为证券从 Nasdaq/CQS 删除；[发行人 8-K](https://www.sec.gov/Archives/edgar/data/719739/000119312523073665/d485308d8k.htm)称 3 月 10 日停牌、3 月 28 日在 Nasdaq 悬牌。这些后验字段与 `T1` 存在差异，不能将 00:00:01 当作已证明的真实恢复交易，更不能将其当成交价格。当前 RSS 不能证明历史那天呈现了相同代码或字段；差异原因和最终处置仍未验证。两源可能共享上游停牌消息，不是独立样本。

参见同目录 `SIVB_HALT_CASE_AUDIT.md`：正价及日成交量不证明当日开盘可成交；停牌记录也不能补出缺失原始开盘价、可成交数量、订单排队或 OTC 最终回收。继续缺少永久证券标识、完整历史成分、公司行动和完整终止收益等数据。

## 下载、运行与权限

```sh
cd /Users/chrise/GitHub/Vibe-Trading
mkdir -p agent/research/high_quality_factors/data/quant_lodge_halts_8344d84
for year in 2019 2020 2021 2022 2023 2024 2025; do
  curl -fsSL "https://raw.githubusercontent.com/Quant-Lodge/ticker-reference-data/8344d84c753753af9594e6018950b16635a66907/history/halts/${year}.csv" -o "agent/research/high_quality_factors/data/quant_lodge_halts_8344d84/${year}.csv"
done
python3 agent/research/high_quality_factors/halt_history_qa.py > /tmp/halt-history-qa.json
PYTHONPATH=agent PYTHONDONTWRITEBYTECODE=1 python3 -m unittest research.high_quality_factors.test_halt_history_qa -v
```

脚本先比对所有本地文件的 SHA-256，随后生成 JSON；任何字节差异均报错。Nasdaq 当前查询的内容可能变化，不能保证日后重新下载得到本次 SHA：完整复算需要已留存的本地原始 XML。脚本不访问网络，不产生经济指标，也不向因子或执行回放注入数据。

在检查时未确认该 GitHub 汇编的明确开源数据许可，不能推定公开下载等于允许再分发或商业使用；应在正式使用前核对各上游及提供者条款。[Nasdaq RSS 条款](https://www.nasdaqtrader.com/content/administrationsupport/agreementstrading/THRSSFeedTermsCond.pdf)对编辑、修改或误导性组合有约束并不保证完整及时准确，具体再分发权限需另行核实。这里仅保留本地忽略的原始文件及少量核查事实。
