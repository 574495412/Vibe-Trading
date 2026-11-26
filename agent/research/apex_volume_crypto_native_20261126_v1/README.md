# APEX 180 日突破的放量确认

从 APEX 的固定版本提取 4 小时入场规则。收盘价超过此前 1,080 根 K 线最高价，同时满足 `close > SMA50 > SMA200`，放量组另要求当前成交量大于 20 根均量的 1.5 倍。均量包含已经结束的信号 K 线。原策略使用八个资产及独立的止损和出场，本轮只筛选本地日更 80 个币安永续合约的入场信号。 [冻结方案](protocol.json) · [固定源码](https://github.com/EstebanSP23/crypto_systematic_research/blob/4fe0d2934b3bff5e3ad329897de3b51382446684/2_strategies/02_apex_no_pyramid/walkforward.py)

## 原生因子结果

使用隔离的 Vibe-Trading Registry 和 `factor_analysis`，分别检验完整样本、上半年和下半年至 11 月 9 日，共六次。标签从确认信号五分钟后开始，主标签持有四小时，分组仅使用同一日既定币池。24 小时标签允许重叠，仅用于描述后续价格分布。

| 信号条件 | 四小时 Rank IC | IC 为正的比例 | 有标签的信号数量 |
|---|---:|---:|---:|
| 新高与趋势 | -0.01387 | 45.64% | 361 |
| 新高、趋势与放量 | -0.01440 | 45.41% | 267 |

放量组相对其他已满足新高及趋势的样本，后续 24 小时价格收益的第 90 百分位从 +5.07% 升至 +9.74%，中位数从 -0.88% 降至 -2.13%。两个半年分段的放量组 IC 均为负，候选未通过预设门槛。原源码的入场函数独立核对了 355 项因子和价格标签，包含全部 267 个放量信号。两条隔离 SDM 研究记录在筛选后登记并禁用，资金账户及 bench 记录均为零。 [原生结果](result.json) · [独立检查](independent_spot_check.json) · [SDM 凭证](sdm_receipt.json)

## 公开来源

- GitHub 的 APEX 公开了可执行规则与许可证，已按提交和文件哈希固定原始入场条件。 [APEX 规则](https://github.com/EstebanSP23/crypto_systematic_research/blob/4fe0d2934b3bff5e3ad329897de3b51382446684/2_strategies/02_apex_no_pyramid/README.md)
- 抖音的公开示例给出放量、趋势位置和入场确认思路。作者对如何判定放量留有主观判断。YouTube 检索命中了突破教程和海龟规则，首轮未取得这个教程的完整可核查规则。TikTok 尚无可入账的完整规则。 [抖音公开文字](https://www.douyin.com/shipin/7344668444211595315) · [YouTube 索引摘要](https://www.youtube.com/watch?v=kH6ju-V7P08)
- Binance 公开带单页面的一个长历史样本显示低于三成的近期胜率和正收益，公开页面缺少入场规则，而且样本标注含 TradFi。OKX 按当时榜单、至少 180 天带单记录探查前三个样本，公开端点返回两组共 160 条已平仓记录，另一组未返回。个别样本收益高度集中在少数交易。榜单样本存在选择偏差且缺少完整标记净值。 [Binance 公开样本](https://www.binance.com/en/copy-trading/lead-details/4532994172262753536?timeRange=30D) · [OKX 官方接口](https://www.okx.com/docs-v5/en/#copy-trading-rest-api-get-lead-trader-lead-position-history) · [样本归因](okx_position_profile.json)

复算使用 `study.py`、`freeze.json`、原始因子和标签 CSV，以及各分段的原生输出。既有资金策略继续以各自原生账户为对照。
