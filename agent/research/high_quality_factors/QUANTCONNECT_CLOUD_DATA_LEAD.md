# QuantConnect 数据源线索：云端可用性与本地边界

核查日：2026-11-03。本报告仅基于公开文档及来源方声明；**没有创建账号、
连接账户、购买数据、提交云端代码或下载行情**。尚无数据通过本项目的冻结
准入合同，因子和账户收益仍为 UNKNOWN。

## 公开说明可确认什么

- QuantConnect 的 [US Equity Security Master 产品页](https://www.quantconnect.com/data/quantconnect-us-equity-security-master)
  表示其公司行动和代码映射数据从 1998 年开始，涉及约 27,500 只美国证券；
  产品页标示云端使用免费、本地下载 $600/年。是否符合实际账户、地区与
  使用条款应在取得服务前重新确认。
- [AlgoSeek 美国股票产品页](https://www.quantconnect.com/data/algoseek-us-equities)
  声称自 1998 年起覆盖美国 SIP 上市及退市证券，提供 tick 至日线；该页标示
  云端访问免费，日线本地完整批量下载 $2,136、批量日更 $600/年。产品页上
  本地方案和依赖可能需要分别付费，**上述不是最终报价**。
- [US Equity Coarse Universe 说明](https://www.quantconnect.com/docs/v2/writing-algorithms/datasets/quantconnect/us-equity-coarse-universe)
  将该数据描述为每日美国股票宇宙，历史自 1998 年开始；其
  [产品页](https://www.quantconnect.com/data/quantconnect-us-coarse-universe-constituents)
  标示云端宇宙选择免费。以上历史覆盖、证券数量和无幸存者偏差均是供应商
  宣称，未通过本项目的实证审计。
- 官方 [数据许可说明](https://www.quantconnect.com/docs/v2/cloud-platform/datasets/licensing)
  区分云端许可和本地下载许可。[数据使用说明](https://www.quantconnect.com/docs/v2/cloud-platform/security-and-ip)
  与[服务条款第 2.6 节](https://www.quantconnect.com/terms)禁止把云端平台数据
  或可重构其数据的输出经日志、下载、API、网络等方式导出；符合条件的本地
  数据下载及机构派生数据协议是单独路径。云端免费**不等于**可以将原始数据
  复制到本地仓库、运行本地复核或再分发。遵守实际条款，不能通过编码、截图
  等方式绕过限制。

## 与本项目冻结合同的差异和未知

该来源可能支持受许可条件约束的**云端独立研究线索**，但不能凭产品页认定
它满足本项目的完整市场、证券级身份或数据时间要求，也不能当成本地数据包。
目前没有经许可取得实际数据、云端历史或账号，因此以下事项均未验证：

1. 2004–2025 年逐日普通股历史的完整性，证券稳定 ID 与复用代码的对应，
   退市、合并对价及不可交易证券的覆盖。官方证券主表说明明确
   [不包括 OTC 股票](https://www.quantconnect.com/docs/v2/writing-algorithms/datasets/quantconnect/us-equity-security-master)。
2. 历史价格与公司行动是否保留**当时可知的数据版本**，以及每条行动的公告、
   除权、对价和到账时刻。官方文档说明回测中的公司行动在美东午夜触发，
   实盘数据通常在美东早晨到达；这不等于已经验证原始公告或实际到账时刻。
3. 该云端平台的市场开盘成交、股票拆分、股息、合并和退市行为，是否与本项目
   信号收盘、次日开盘、10bp 成本及分别核验到账时间的账户合同一致。必须逐项
   检查，不能因名称相似而视为同一账本。
4. 订阅、计算配额、原始结果及审计输出的可用范围；任何可导出的摘要或派生
   内容也需遵守实际许可，不能用于重建平台数据或规避条款。

## 其他线索

- [MarketParquet](https://marketparquet.com/pricing) 标示免费样本为近一年、
  2000 年起历史档另行付费；[数据说明](https://marketparquet.com/data-quality)
  称价格经拆股调整，部分股票股利及大型分立可影响调整，历史文件也会被后续
  修订。不能仅凭代码和调整后开盘价得到永久身份与可成交原始开盘。
- Engo Capital 的[提供者公开介绍](https://www.reddit.com/r/ai_trading/comments/1w7kseo/we_put_a_survivorshipfree_us_equities_lake_behind/)
  自称有免费账户历史接口，但同时披露历史档原始开高低价与调整后收盘价混用、
  公司行动为回溯快照及上游授权状态变化。当前账户权限和再提供许可未核验；
  本机请求站点时 TLS 主机名校验失败，未关闭校验或请求数据。
- [Wealthnow 数据说明](https://app.wealthnow.io/docs/market-data)称其历史
  股票价格和行动接口需要 Starter 及以上方案；[价格页面](https://wealthnow.io/pricing)
  所列 Starter 为付费服务。其自身也指出历史行情存在来源拼接、部分身份和
  行动时钟限制；未订阅，不能将其描述为已获取的公开免费数据包。

若将来取得适用账户或本地许可，须先固定版本和权限、核对历史可知时刻和
原始价格口径，独立审计完整账本；如只能云端访问，独立云端计算必须明确标注
为不同执行环境，不能静默替换本地冻结方案。
