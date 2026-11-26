# 加密永续因子优化目标

核心目标是找到能提高加密永续完整账户净收益、增加大额净盈利的选币和入场因子。以线上归档 NFI 为基准，用相同仓位和杠杆验证因子增量，单列仓位分配、加仓和风险控制的贡献。先验证单因子，再检验机制互补的多因子组合以及与 NFI 并行的同账户组合。

从 GitHub 固定提交、作者文章、YouTube、TikTok、抖音和 Binance、OKX 公开带单记录寻找机制。视频优先提取可按时间复核的选币、入场和基准价格规则。带单先复算杠杆、仓位、已平仓范围和盈亏集中度，再提取可由历史数据重建的规则。币安的榜单 ROI 以收益除以历史最大基础资金计算，需保留来源口径。研究保存采集时点、输入哈希、冻结规则、未通过版本及缺失证据。 [币安永续带单指标](https://www.binance.com/en/support/faq/detail/54aa6d3b43bc4f6eb4a3a6e3aea40acd)

一组 OKX 公开样本有 100 条已平仓记录，全部为空头，盈利最大的五条占样本毛利的 70.92%。这五条的报告杠杆中位数为 100×，保证金中位数约 2,159 USDT，高于全样本的约 345 USDT。后续因子筛选使用固定账户杠杆与可比持仓条件，比较价格方向和大额盈利机会。 [公开样本复算](apex_volume_crypto_native_20261126_v1/okx_reported_leverage_attribution.json) · [OKX 历史接口](https://www.okx.com/docs-v5/en/#copy-trading-rest-api-get-lead-trader-lead-position-history)

通过 Vibe-Trading Registry 和 `factor_analysis` 检验排序、方向、分段稳定性与正负两侧尾部。通过的候选进入 Freqtrade 原生执行链，按相同起始资金、币池、杠杆、交易成本和资金费重放，记录逐五分钟标记净值。主指标是完整账户净收益增量和自然平仓净盈利达到入场前账户净值 1% 的笔数，同时报告按 USDT 的大额交易、最大回撤、交易数、最大单笔亏损与盈利集中度。连续长窗口和较晚的保留窗口均完成对账后再判断策略优劣。

首批结果包括放量突破、急跌折价、同类币收益扩散和正资金费走高时的相对弱势。新因子仍未通过账户准入。 [APEX 结果](apex_volume_crypto_native_20261126_v1/README.md) · [急跌折价结果](perp_discount_reversal_20261126_v1/README.md) · [收益扩散结果](crypto_peer_spillover_20261126_v1/README.md) · [资金费与弱势结果](perp_funding_weakness_20261126_v1/README.md)

跨 2025–2026 年的方向分解试验增大了 +5% 的命中率，同时增大 −5% 的命中率。只预测方向的模型在两个年份的排序结果均为正，可以保留为下一轮候选线索，尚无资金账户证据。 [方向分解结果](crypto_tail_decomposition_20261126_v1/README.md)

从收益排序扩展到大额盈利时，2024–2026 年的动量拥挤因子三段 Rank IC 均为负。随后冻结的 2023 年前向价格对照中，20 日反转高于 1 日反转的 Rank IC，但两侧大额亏损也更多，多空等权的平均五日价格标签只改善 0.15 bp。两项研究均未通过原生账户准入。 [动量拥挤结果](crypto_comomentum_20261126_v1/README.md) · [2023 年反转对照](crypto_reversal_2023_20261126_v1/README.md)

归档 NFI 的 2026 年单边 15 bp 回放中，24 笔自然平仓净赚至少 25 USDT。金额最大的五笔有四笔来自 Top Coins 多头，组内的首仓保证金明显更高。未加仓子样本中，按首仓保证金衡量的 10% 净盈利发生率在其他多头更高。研究在大额净盈利计数之外保留归一后的判断，并跟踪高波动日的收益和日内回撤。 [NFI 逐笔归因](../../../freqtrade/research/crypto/nfi80_online_baseline_20261125_v1/winner_attribution.json) · [高波动分组](../../../freqtrade/research/crypto/nfi80_online_baseline_20261125_v1/volatility_regime.json)

系统性急跌后的确认反弹有一例来自 2025 年年度回放的极端行情。排除这组日期后，169 次事件的原生筛选显示，跌幅与反弹组合没有超过纯跌幅对照的 +5% 频率，两档价格标签均为负。该假设未进入资金账户。 [急跌反弹筛选](crypto_panic_rebound_20261126_v1/README.md)

两市场同时有可比价格的 3,646 个四小时时刻中，现货领先加权在 2026 年的 Rank IC 为 −0.00093，两个回放成本档下的多空平均价格表现均为负。进一步使用 2025 年 NFI 已完成交易训练标签评分，对 2026 年样本外预测时，新增市场特征在两档各获得 14 笔大额盈利，笔数与仅用标签的规则相同，周内排序也较弱。冻结的标签评分已单独登记作为首仓放大候选。 [现货领先筛选](crypto_spot_lead_20261126_v1/README.md) · [NFI 样本外预测](nfi_entry_payoff_20261126_v1/README.md) · [首仓方案](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/tag_payoff_protocol.json)

完整负资金费及相对波动信号在 2025–2026 年共有 574 个可比 UTC 日。折扣规则未提高大额盈利出现率，15 bp 档补计已发生的标记价资金费后，选中机会平均仍为 −0.403%。研究继续按更早的 2024 年原生窗口准备独立市场状态验证。 [负资金费研究](crypto_funding_drag_20261126_v1/README.md)

主动卖盘下的价格吸收在 2024–2025 年共 3,750 个配对时刻的 Rank IC 为 +0.00994。套到已有 NFI 多单，同输入下抓到 16 笔达到入场前账户净值 1% 的盈利，少于纯价格反转的 20 笔。独立的链上美元稳定币供给和币价错位因子在 2024–2026 年 145 个匹配周里，Rank IC 为 −0.01473。两个候选均保留结果并停止晋级。 [卖压吸收](crypto_sell_absorption_20261126_v1/README.md) · [链上供给](crypto_stable_supply_20261126_v1/README.md)

周末反转在 148 个周末的 Rank IC 为 +0.06793，低于同窗口纯跌幅反转的 +0.07838。单边 15 bp 档，前四多头平均价格标签 −0.134%。CME 扩展周末交易后的 23 个周末中，候选的 +5% 命中率为 13.04%，低于纯跌幅反转的 14.13%。未进入资金账户。 [周末反转证据](crypto_weekend_reopen_20261126_v1/README.md)

根据 Brian Shannon 的 YouTube 公开课，将关键事件锚定用于加密永续，覆盖 2024、2025 两个完整年份。放量突破后，锚定 VWAP 的前四多头在单边 15 bp 下，24 小时和 72 小时平均价格标签分别为 −0.680% 和 −1.448%。72 小时的 +5% 发生率为 20.32%，低于同事件纯价格动量的 21.94%，−5% 发生率则更高。两组均未进入资金账户。 [筛选与复算](crypto_avwap_breakout_20261126_v1/README.md) · [YouTube 公开课](https://www.youtube.com/watch?v=ZKM61HfY5fY) · [作者访谈](https://alphatrends.net/archives/cmt-associations-fill-the-gap-featuring-brian-shannon/)

抖音的盘口吸收示例提出卖单补充后突破失败这一可检验机制。币安深度支持检验聚合厚度差。冻结的 2024–2025 年跨月筛选验证了 1,152 份日档，225 个时点的近端减远端厚度差 4 小时 Rank IC 为 −0.01104，单边 15 bp 后的前四价格标签平均 −0.414%，+5% 频率 2.22%，未进入资金账户。OKX 的 400 档 PENGU 永续历史档已实样重建，118 组成交中有 117 组关联到对应价位的可见挂单量减少。该片段仅用于验证数据可关联。 [盘口因子与 L2 证据](crypto_depth_gradient_20261126_v1/README.md) · [抖音公开描述](https://www.douyin.com/video/7702697782688130665) · [OKX 历史盘口接口](https://www.okx.com/docs-v5/en/#public-data-rest-api-get-historical-market-data)

OKX 逐档补单研究完成两个完整日历年的 48 个固定采样日。46 个合格时点的 4 小时 Rank IC 为 −0.00087，与同窗主动成交额差的 +0.04213 有差距。候选单边 15 bp 后前四平均价格标签为 −0.490%，+5% 频率 2.72%，低于价格动量的 3.80%。候选未进入资金账户。 [补单研究与逐笔复算](crypto_okx_replenishment_20261126_v1/README.md)

币安大户空头持仓相对人数的集中度与总持仓增长组合，完成 2024–2026 年 69 个采样日与 24 次项目原生筛选。4 小时候选在 276 个匹配时点的 Rank IC 为 +0.01573，未加权对照为 +0.03261。候选在 2026 年的 Rank IC 为负，15 bp 全段前四平均价格标签 −0.449%。候选未进入资金账户。 [持仓因子研究](crypto_position_size_gap_20261126_v1/README.md)

币安永续的中间 Deribit DVOL 贝塔因子在 2024–2026 年 148 个匹配周的 Rank IC 为 +0.04639，三个年度均为正。单边 15 bp 后前八平均价格标签为 −0.725%，+5% 和 −5% 频率分别为 27.03% 和 40.88%。跨期收益门槛未通过。 [期权隐含波动率研究](crypto_dvol_beta_20261126_v1/README.md)

2024 年 NFI 原版单边 15 bp 完成原生回放及 105,408 点标记净值对账。净收益 +575.26%，最大回撤 43.01%。527 笔自然平仓中，35 笔净赚至少 50 USDT，100 笔达到入场前账户净值的 1%。同一 15 bp 成本下，2025 年原版净收益 +979.95%，最大回撤 20.86%，85 笔达到资产净值的 1%。 [2024 对账](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/annual_2024_verified_progress.json) · [2024 尾部](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/annual_2024_original_15bp_trade_scale.json) · [2025 对账](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/annual_verified_progress.json)

2024 年固定 12 仓放大版在同一 15 bp 账户口径完成对账。净收益 +699.97%，最大回撤 45.94%。达到首仓前净值 1% 的净盈利有 109 笔，比同年原版增加九笔。425 笔进出时钟和价格相同的单次入场，首仓金额变化对应约 1,239.51 USDT 的净损益差。跨年连续钱包的四个方案均已登记，先跑跨分片持仓的原生同账验证，其后进入 2024–2026 完整回放。 [2024 账户比较](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/annual_2024_fixed12_15bp_verified.json) · [连续账户输入与现金预检](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/continuous_native_binding_preflight.json)

2025 年 NFI 原版 8 bp 全年对账完成。净收益 +1,100.34%，最大回撤 19.67%，581 笔交易中有 92 笔自然平仓净赚至少首仓前账户净值的 1%。与同规则的 15 bp 档相比，终值增加 1,203.86 USDT。后续因子须在相同成本档与完整窗口对照。 [两档原生账户](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/annual_2025_original_fee_comparison.json)

NFI 固定放大账户内的空头加仓上限完成 2026 年 1 月至 11 月 9 日两档回放。15 bp 账户净收益提高 31.06 个百分点，8 bp 两组逐笔成交与 89,917 个净值点相同，收益和回撤均持平。后续保留窗口未通过准入。 [两档逐笔路径](../../../freqtrade/research/crypto/nfi80_online_rebuy_cap_20261125_v1/cost_path_comparison.json) · [后窗准入结果](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/short_rebuy_cap_reserve_admission.json)

按日初 BTC 波动分组，单边 15 bp 的 12 仓 NFI 在 2024、2025、2026 三个已对账窗口里，高波动日平均净收益和日内回撤中位数都更高。2024 年最差单日净值下跌 26.29%，该日日初属于其他波动组。14 仓相对 12 仓的完整日增量，主要来自 2025 年的其他波动日及 2026 年的高波动日。 [跨年分组与对应账户](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/volatility_across_years_15bp.json)

五分钟涨跌半方差因子在 2024–2026 年的 1,038 个共同日期取得 +0.04806 的 Rank IC，略低于一日反转。15 bp 档空头平均价格标签 +0.035%，2024 年为负。合并期 +5% 命中率为 20.07%，低于一日反转的 22.69%，两侧均未进入账户回放。 [涨跌半方差筛选](crypto_signed_semivariance_20261126_v1/README.md)

24 小时涨跌幅移出旧收益的因子，在 2024–2026 年 6,254 个匹配时点的 1 小时 Rank IC 为 −0.00535，最近一小时反转为 +0.03146。单边 15 bp 的 4 小时多、空价格标签平均为 −0.322% 和 −0.277%。11 月 10–25 日的 95 个晚窗时点，候选 1 小时 Rank IC 为 −0.03315。未进入资金账户。 [历史与晚窗筛选](crypto_rolling_reference_20261126_v1/README.md)

2025 年单边 8 bp 的 NFI 原版、线上归档 12 仓放大版与 14 仓版均完成原生回放和独立对账。净收益依次为 +1,100.34%、+1,545.57% 和 +1,631.17%，最大回撤 19.67%、20.39% 和 22.22%，大额净盈利分别为 92、98 和 100 笔。14 仓比 12 仓多 855.97 USDT，其中 519 笔同一进出时钟和价格的单次入场，首仓规模变化对应 799.71 USDT。 [原版与 12 仓](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/annual_2025_fixed12_8bp_verified.json) · [12 仓与 14 仓](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/annual_2025_boost14_8bp_verified.json)

在实际 12 仓回放入场中，用 2024 年拟合前日收益与 140 日流动性排名的交互。2025 年与 2026 年的四个成本对照里，按同样笔数从已发生的交易选前四分之一，大额赢家分别多 1、3、1、1 笔。2026 的两个成本档来自同一笔 ZEC。冻结阈值在 15 bp 两年合计只选出 60 笔大额赢家，标签基线为 61 笔。新因子未通过原生账户准入。 [样本外结果与逐笔对账](nfi_liquidity_conditioned_entry_20261126_v1/README.md)

连续账户新增截至 2026 年 11 月 25 日 23:55 UTC 的延长方案，覆盖 1,060 个币池决策日和 305,280 个预期五分钟估值点。已补齐 222 个合约和 1,776 个数据序列。延长窗口用完整 12 根五分钟标记价重建旧窗口 11 月 9 日 05:00 的截断小时，所有合约开盘标记一致。固定 Freqtrade 版本已完成原生输入核验，四个延长账户进入回放队列。 [延长协议](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/continuous_november_protocol.json) · [原生预检与计划](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/continuous_november_source_gate.json)

2024 年单边 15 bp 全年，14 仓版净收益 +915.40%，比归档 12 仓的 +699.97% 高 215.44 个百分点。最大回撤从 45.94% 升至 51.74%，净赚至少首仓前净值 1% 的笔数从 109 增至 117。14 仓独有的 32 笔自然平仓合计净赚 896.68 USDT。原跨年回放的技术验证已逐笔通过，包含跨分片的 INJ 持仓和全部 4,608 个五分钟净值。 [2024 原生账户对照](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/annual_2024_boost14_15bp_verified.json) · [原生分片验证](../../../freqtrade/user_data/crypto_quant/nfi80_extended_windows_20261126_v1/continuous_native_replays_20261126/witness/matched.json)

52 周高点锚定用延长后的 2024–2026 年币池、交易行情、历史标记价和资金费验证了 151 个共同周。合并 Rank IC 为 +0.04548，高于 52 周动量的 +0.03720。单边 15 bp 下，候选空头平均净机会为 +0.393%，低于 52 周动量的 +0.659%，大额亏损比例也更高。两侧均未进入账户回放。 [周度和资金费对照](crypto_weekly_high_anchor_20261126_v1/README.md)

2024 年 14 仓最大回撤端点已按币种对账。4 月 13 日 11:10–21:30 UTC，14 仓和 12 仓净值分别下跌 51.74% 和 44.37%。同一谷底，所有持仓均为多头，两账户按标记价重建的总名义敞口分别为净值的 3.26 倍和 1.74 倍。 [回撤与敞口归因](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/annual_2024_capacity_drawdown_attribution.json)

下行贝塔溢价在 151 个共同周的含资金费 Rank IC 为 −0.05619。另在前一 BTC 周为负的 77 个共同周，高下行贝塔空头单边 15 bp 后平均 +0.534%，其中 2024 年为负，2026 年低于同期 BTC 空头，且大额盈亏频率未通过两项对照。独立重算 72 组经济统计，两项规则均未进入资金账户。 [原生筛选与独立对账](crypto_downside_beta_20261126_v1/README.md)

14 日动量与流动性双排序完成 2024–2026 年 32 次原生诊断。62 个共同决策日中，高流动性赢家的含资金费 Rank IC 为 +0.14010，单边 15 bp 的平均净机会 +0.452%，纯动量对照为 −2.565%。候选的大额盈亏频率均改善，但 2026 年平均净机会 −1.342%，两档成本均未过分年门槛。低流动性输家也未通过。 [双排序与独立复算](crypto_momentum_liquidity_20261126_v1/README.md)

2026 年同 20 个窗口下，高流动性赢家的 −1.342% 高于等权币池的 −2.256% 和 BTC 永续多头的 −1.725%。再向前检验 2023 年的 14 个决策时点，原数据口径得到 9 个匹配窗。使用交易所实际结算标记复算后得到 10 个同窗，高流动性赢家仍落后纯动量，低流动性输家未提高大额盈利频率。 [同窗归因](crypto_momentum_liquidity_20261126_v1/market_diagnostic.json) · [2023 年验证](crypto_momentum_liquidity_20261126_v1/earlier_2023/README.md)

主验证优先 2025 年 1 月至 2026 年 11 月 25 日。12 仓与 14 仓先执行同一 15 bp 的连续原生账户。市场参照显著性反转在同一时期完成 98 个共同周筛选，15 bp 空头平均净机会 +1.215%。2026 年候选 +1.449%，低于纯价格反转的 +1.524%，两个方向均未通过账户准入。 [两年原生输入登记](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_native_preflight.json) · [显著性反转](crypto_market_salience_20261126_v1/README.md)

完成近两年已结项窗口的 14 仓增益拆解。2025 年两档的相同成交首仓规模贡献 828.74 和 799.71 USDT，各占终值增量约九成。2026 年至 11 月 9 日，两档各自独有成交净差为 46.95 和 51.48 USDT。按首仓前净值衡量的 1% 大额盈利增量来自各自独有成交。 [六组原生账户拆解](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_trade_attribution.json)

首次分岔出现在 2025 年 2 月 2 日和 2026 年 6 月 4 日。分岔前标记净值和已成交订单完全一致，两个年度在各自分岔 K 线内都先填满 12 仓。同根入场确认按冻结日更成交额名次处理。2025 年 15 bp 的额外 NOT 和 1MBABYDOGE 分别排第 76、78。2026 年两档均额外成交 INJ 和 DOT，排名第 20、22。容量和随后余额路径的证据已经拆开。 [原生入场顺序复核](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/entry_capacity_attribution.json)

对同时成交的 NFI 信号，用已有显著性和七日反转与原成交额排序比较。15 bp 两个主窗口的 1% 大额盈利，显著性分别为 10 和 5 笔，成交额对照为 13 和 6 笔。8 bp 两组显著性也未超过对照。两档实际满仓并可等数替换的回顾性样本各四个，变化未进入账户回放。 [同根排序与逐笔复核](nfi_crowded_entry_ranking_20261126_v1/README.md)

单根极端上涨对实现偏度的贡献，在近两年 691 个匹配日获得 +0.01644 的含资金费 Rank IC。负最大单根涨幅对照为 +0.09298。单边 15 bp 下候选多空腿平均净机会为 −0.407% 和 −0.090%，未通过分年收益、预测和大额盈利门槛。 [日内偏度筛选与复算](crypto_extreme_bar_skew_20261126_v1/README.md)

优先执行的两年连续账户，其 2025 年币池和原始行情与同年独立回放逐项对齐。另对已完成的 12 个账户核对 10,205 笔原生成交对应的交易行情时间及成交量；所有成交区间均有正成交量，两个历史全币池零量区间无成交。 [输入与局部运行互证](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_annual_input_parity.json) · [成交时间核验](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/native_fill_volume_audit.json)

按近两年已经对账的年度钱包复算 BTC 急跌切片。单边 15 bp 时，2025 年 10 月 10–11 日 UTC 的 14 仓与 12 仓净收益为 +38.07% 和 +38.03%，14 仓多增 129.81 USDT，占全年 909.33 USDT 终值差额的 14.27%。2026 年按 BTC 日内回撤选取的 2 月 5–6 日内，两档成本的两版净值逐点各自一致。切片保留了事件前原有余额和仓位。 [原生账户切片与净值对账](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/market_stress_15_8_audit.json)

以首仓前五分钟账户净值的 ±1% 衡量大额自然平仓。单边 15 bp 下，14 仓在 2025 年增加四笔大额盈利，大额亏损仍为三笔，亏损金额多 82.23 USDT，大额净损益多 487.86 USDT。2026 年至 11 月 9 日增加一笔大额盈利，大额亏损各一笔，大额净损益多 61.47 USDT。2025 年大额净损益增量以共有首仓贡献为主。 [盈亏金额和账户终值对账](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_trade_tails.json)

按同一 UTC 时段校正的四小时成交量动量在近两年 2,079 个匹配时点获得 −0.02697 的含资金费 Rank IC，两个年度为负。单边 15 bp 后，多空平均净机会分别为 −0.305% 和 −0.285%。多头 +5% 频率比纯价格动量多 0.21 个百分点，−5% 频率也多 0.14 个百分点。两侧均未进入资金账户。 [时段成交量筛选和独立复算](crypto_session_volume_20261126_v1/README.md)

按原生过程审计 BTC 200 日均线能否约束 NFI 第 13、14 笔多仓。2025 年 15 bp 最大回撤谷底，14 仓和 12 仓的成交价名义敞口分别为标记净值的 3.06 和 2.35 倍，当时 BTC 高于均线。门槛在两个年度的已完成账户中确定拦到四笔原生多仓，全部盈利，无待定同根成交顺序。未通过进一步执行的证据要求。 [成交与回撤对账](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/sma_capacity_audit.json)

2025 年 1 月 1 日至 2026 年 11 月 25 日 23:55 UTC 的连续基线完成。线上归档 12 仓在单边 15 bp 下从 1,000 USDT 增至 33,677.13 USDT，净收益 +3,267.71%，最大五分钟回撤 25.27%。共有 878 笔自然平仓，141 笔达到首仓前净值 1% 的盈利。逐点核验 199,872 个净值，并确认 2025 共同区间 105,119 个标记点及截止前 1,758 笔成交全等、AVAX 空单实际跨年。14 仓同窗、同档原生回放已启动。 [账户对账](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_15bp_12_verified.json) · [跨年证据](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_completed_prefix_audit.json)

2026 年同期原生路径对照显示，跨年续跑至 11 月 8 日收益 +135.05%，1,000 USDT 单年重启为 +142.40%。完整连续账户随后降到最大回撤 25.27%。从 11 月 10 日至 11 月 21 日谷底，连续账户下跌 15.45%，短窗空仓起跑版下跌 1.50%。以原生成交与资金费重建峰谷，WLD、APT、PHA 三笔已有多仓合计拖累约 10,468 USDT，均累积 12 次或以上入场。 [同窗账户路径](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_reset_audit.json) · [最大回撤逐笔重建](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_drawdown_audit.json)

把已有的两倍同时占用保证金门槛套到 Top Coins 和 Rebuy 真实成交路径。WLD 与 APT 的峰值同时保证金约为首仓 1.20 倍，只有 PHA 会在谷底前触及门槛。门槛也会触及两笔达到首仓前净值 1% 的已实现 Rebuy 盈利。连续 15 bp 的纯 145 有 26 笔达到该盈利门槛，均未触及两倍同时保证金。方案未通过进入资金回放的筛选。 [逐笔敞口和盈利尾部](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/long_adjustment_margin_result.json)

永续资金费结算从四或八小时加快到一小时的样本共有 53 个决策日和 56 个多头机会。单边 15 bp 的 24 小时标签平均净收益 +1.39%，其中实际资金费贡献 +3.68 个百分点，价格贡献 −1.99 个百分点。大额亏损比例为 41.07%，两个年度的方向 Rank IC 均为负。冻结的多空筛选均未进入资金账户。 [原生筛选和资金费分项](crypto_funding_interval_20261126_v1/README.md)

资金费提频事件加入独立 BTC 永续空头后，52 个共同日期的 15 bp 平均净机会为 +0.79%，保留现金的相同多头金额对照为 +0.99%。对冲少一个 −5% 日期，也少两个 +5% 日期。两档年均净机会均未超过现金对照，未进入原生资金账户。 [对冲及同仓位现金对照](crypto_funding_cadence_hedge_20261126_v1/README.md)

收益离散度切换在近两年 692 个共同日的含资金费 Rank IC 为 +0.01078，低于固定反转的 +0.05902。高离散度下固定动量的 Rank IC 为 −0.07790，低离散度下仍为 −0.04369。15 bp 候选两侧平均净机会均为负，未进入资金账户。 [原生筛选与状态拆解](crypto_dispersion_regime_20261126_v1/README.md)

已封存 A05 的上市初期空头原定入场日与线上 NFI 日更 80 币池的交集为零。287 个意向覆盖 2025 年 1 月至 2026 年 8 月。唯一被现有 NFI 市场资料覆盖的 BIO，在原拟下单时已完成 289 根五分钟 K 线，800 根原生预热仍会过滤该时点。沿用现有币池及预热时，此策略不能贡献组合成交。 [资格逐笔复核](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/listing_sleeve_capacity.json) · [原生预热见证](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/listing_startup_witness.json)

固定复核此前保存的三位 OKX 样本。新公开历史请求均返回 403。封存的两个可读空头样本开仓前 24 小时涨跌幅中位数分别为 +1.06% 和 −2.48%，第二组在日更币池中的同期收益中位排名为 63.75 百分位，61 个匹配开仓时点集中于八天。公开平仓切片所见的入场环境有差异，无法恢复同一方向信号或近两年账户口径。 [公开记录与市场时钟](crypto_public_copy_history_20261126_v1/README.md)

将普跌时做空相对抗跌币单独定义为本地实验，在公开样本最早开仓前完成 282 个同日期筛选。候选在 15 bp 档的平均净机会 −0.192%，不及最强八币空头的 −0.156%。候选较对照减少 −5% 出现率，也减少 +5% 出现率。含资金费 Rank IC 为 −0.00846，未进入资金账户。 [独立定义、原生诊断与复算](crypto_resilient_short_20261126_v1/README.md)

Top Coins 多仓持有七天后仍亏损的诊断，在 15 bp 连续账户中 2025 年零命中，2026 年三笔。继续持有至原始终点合计使三笔标记损益下降 1,992.26 USDT，其中 JUP 改善，APT 与 WLD 恶化。双年度证据未达到冻结条件，未进入原生钱包。 [原路径标记诊断](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/top_coins_seven_day_exit.json)

近两年连续账户完成单边 15 bp 的两版原生回放及独立对账，每版核验 199,872 个五分钟净值点。14 仓净收益 +3,574.95%、最大回撤 24.95%，归档 12 仓为 +3,267.71% 和 25.27%。自然平仓由 878 增至 889 笔，大额净盈利由 141 增至 146 笔，按首仓前账户净值的 1% 统计。期末多赚 3,072.36 USDT，主要来自相同成交的首仓规模差异。2024 年压力窗口的 14 仓回撤为 51.74%。已启动 8 bp 连续复验，14 仓实现仍限定为历史回测。 [两年账户与成交归因](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_15bp_comparison.json) · [最大回撤归因](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_15bp_drawdown_comparison.json)

2024 年 4 月压力窗的共同峰谷内，14 仓较 12 仓多跌 7.37 个百分点。未匹配首仓合计拖累 9.17 个百分点，匹配首仓抵消 1.80 个百分点。14 仓的四笔未匹配新多仓中，GALA 和 MANTA 用到第 11、12 仓，ETH 和 ONG 用到第 13、14 仓。近两年连续账户的 11 笔独有自然平仓都用到扩出的仓位，含五笔大额盈利。该结果为原生成交归因，新增控制后的经济效果仍待验证。 [压力窗与连续账户的成交对账](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/stress_campaign_comparison.json)

将已冻结的全市场急跌信号应用到同一 15 bp 连续账户的多头首仓。2024 年压力窗四笔未匹配多仓全部命中，四笔随后都自然盈利。在排除原研究例外信号窗口后，14 仓在 2025 和 2026 分别命中 90 和 38 笔多仓，合计净赚 9,223.84 USDT，含 34 笔净赚首仓前净值 1% 的大额盈利，零笔同口径大额亏损。开仓过滤未通过冻结准入条件。 [冻结及逐笔对账](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/panic_entry_audit.json)

15 bp 连续账户的空单自然平仓分别为 12 仓版 185 笔、14 仓版 187 笔，净损益分别为 −1,008.04 和 −1,003.53 USDT。14 仓的 NEAR 562 空单首仓后加仓 47 次，净亏 5,766.03 USDT，其余空单合计净赚 4,762.49 USDT。14 仓的 128 笔急跌多单中，17 笔持仓净损益曾跌至首仓前净值的 −1% 或以下，含四笔最终大额盈利。 [多空损益及五分钟持仓路径](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/native_trade_path_review.json)

在更长的 14 仓窗口中，沿用原版空头 Rebuy 累计保证金上限，查到 2024 年 GMT 与 2025 年 DYDX 两笔发现期之前的大额亏损越过上限。对应首仓前净值亏损为 4.25% 与 2.17%，8 bp 的 DYDX 也越过上限且亏 2.14%。已完成窗口的大额赢家均未越过上限。14 仓与空头预算组合通过固定引擎载入检查，两档连续账户完成登记。原 14 仓 8 bp 撮合成功后，15 bp 组合与 8 bp 独立对账重叠执行。 [转移筛选](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/short_rebuy_transfer_audit.json) · [原生两档预检](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/short_rebuy_14_wallet_preflight.json)

按实际成交和五分钟标记价复算越线空单。近两年 15 bp 的 14 仓版中，五笔超过 2 倍累计入场保证金的空单合计净亏 5,630.19 USDT，其余 182 笔合计净赚 4,626.65 USDT。五笔在越线前均已出现至少相当于首仓前净值 1% 的标记亏损。NEAR 越线前最低为 −2.40%，随后达 −17.79%。DYDX 从 −2.13% 到 −2.20%。比较基于原成交路径，组合的收益和回撤以完整账户为准。 [原生路径和逐笔回款复算](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/short_rebuy_cap_path.json)

固定 Freqtrade 引擎加载 14 仓加空头预算的组合。以原预热起点分别截断到首仓与首仓后七天，复现 2025 年 ONDO 145 多头和 2026 年 NEAR 562 空头。信号与原回放一致，各信号行的 232 个字段在两种截断下逐值相等。组合完整账户与出场回调证据仍待验证。 [原生入场时间边界检查](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/active_entry_causality.json)

从已完成的旧 12 仓加上限账户提取 NEAR 和 FARTCOIN 的 1,476 次拒绝请求，用固定 Freqtrade Order 模型重建当时的已成交订单。新 14 仓组合对这些记录逐行复现拒绝，两个回调时钟的行情切片仅含此前已收盘行。现阶段核对了记录请求的处理行为，完整账户效果仍待原生回放。 [请求和行情时间边界](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/short_rebuy_native_callbacks.json)

参考 Yadav 在 2026 年公开的价格冲击波动研究，以本地冻结的 28 日 Amihud 变异系数检验近两年币安永续。99 个共同周的含资金费 Rank IC 为 −0.03961。单边 15 bp 的空头平均周净机会为 +0.984%，胜过两个对照，但净亏至少 5% 的比例升至 25.13%，高于两组对照的 24.12% 和 21.59%。两个方向均未进入资金账户。 [原生因子筛选](crypto_liquidity_volatility_20261126_v1/README.md)

12 仓单边 8 bp 的近两年原生连续回放完成 199,872 点独立对账。期末净值 45,025.41 USDT，净收益 +4,402.54%，最大回撤 24.93%。896 笔自然平仓中有 142 笔净赚至少首仓前净值的 1%，同口径大额亏损有 4 笔。2025 年共同区间的 105,119 个净值点和截止前 1,664 笔成交均与年度回放相等，年界没有在仓。8 bp 的 14 仓已启动。 [连续账户对账](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_8bp_12_verified.json) · [年内成交复核](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_8bp_12_verified_prefix.json)

12 仓两档连续账户的期末净值相差 11,348.28 USDT。8 bp 的自然平仓价格损益多 12,378.07 USDT，实计费用少 2,477.63 USDT。相同的 NEAR 562 空单在 15 bp 加仓 47 次后净亏 5,303.81 USDT，在 8 bp 未加仓且净赚 3.44 USDT。8 bp 连续账户的三笔超出两倍预算的空单均在 2025 年开仓，其中 DYDX 净亏 120.11 USDT。 [净值分解与 NEAR 路径](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_cost_attribution.json) · [8 bp 预算轨迹](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_8bp_12_short_budget.json)

隔离复算 NEAR 原版出场回调，两档各检查 1,389 个五分钟时点。2026 年 8 月 19 日 03:25 UTC，两档均用 1.596 估算当前退出。8 bp 的净利润占首仓名义金额 0.15785%，满足 562 移动止盈要求并及时平仓。15 bp 为 0.01802%，低于 0.10% 门槛，原回调继续持有。两版后续经济结果来自各自已完成的原生账户。 [原始出场与缓存复算](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/near_short_exit_audit.json)

固定 NEAR 退出时的缓存峰值及资金费，按封存的 0.001 USDT 价格步长复核。8 bp 在该时刻只有 1.596 一个价格档同时满足原移动止盈两项条件，15 bp 的该分支没有合格档位。近两年两档 12 仓账户各有 59 笔纯 562 空单走过该退出分支，共同首仓里有 12 笔在两档间切换了分支归属。 [价格档位与全窗退出分支](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/short_exit_price_band.json)

根据 Xue 与 Zhou 的币种级小时反转回归，用 2024 年拟合并固定 192 个合约的系数。近两年 4,161 个四小时共同窗口中，候选含资金费 Rank IC 为 +0.00690，统一反转为 +0.01885。单边 15 bp 后候选多空平均净机会分别为 −0.331% 和 −0.262%。空头的大额亏损减少，大额盈利比例也下降，两侧均未进入资金账户。 [预测与成本对照](crypto_hourly_reversal_fit_20261126_v1/README.md)

原 14 仓 8 bp 连续回放推进至 2025 年 8 月 20 日 UTC 时，310 条策略日志已与 2025 年年度账户逐条核对，均一致。保留同一撮合进程和账户协议，重新安排 15 bp 加上限组在原进程结算后立即启动，节省等待对账的队列时间。 [回放日志复核](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_8bp_14_strategy_prefix.json) · [队列状态](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/short_rebuy_14_queue_priority.json)

高低价估算价差在近两年 99 个共同周的含资金费 Rank IC 为 −0.12232，分别低于零和 Amihud 对照。按单边 15 bp，候选空头平均净机会 +0.133%，净赚至少 5% 的比例 27.53%，低于 Amihud 对照的 +0.265% 和 33.46%。多空均未通过冻结门槛。 [研究结果和原生诊断](crypto_highlow_spread_20261126_v1/README.md)

参考 Fieberg 等人的价格与成交额预测组合，2024 年积累训练历史，2025–2026 年滚动验证 98 个共同周。单边 15 bp 下组合空头平均净机会 +1.195%，高于纯价格预测 +1.170% 与七日反转 +0.974%。但组合 Rank IC +0.00729，低于七日反转 +0.05174，2025 年空头净均值低于纯价格预测，两个方向未获账户准入。 [逐年和原生验证](crypto_trend_ensemble_20261126_v1/README.md)

把原生账户的最大回撤按持仓方向归因。15 bp 的 14 仓在 2026 年 10 月至 11 月峰谷之间，空头标记净损益增加 999.90 USDT，抵消多头亏损的 8.23%；同档 12 仓为 7.00%，8 bp 的 12 仓为 7.47%。8 bp 的 14 仓已核对全部 539 条独立年度策略消息和 232 条首仓放大记录。 [峰谷多空归因](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_side_drawdown.json) · [年度日志核对](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_8bp_14_year_strategy_prefix.json)

14 仓版的近两年 8 bp 账户完成 199,872 点独立对账。期末净值 48,754.77 USDT，净收益 +4,775.48%，最大回撤 24.59%，达到首仓前净值 1% 的自然平仓净盈利 145 笔。同窗 12 仓为 +4,402.54%、24.93% 和 142 笔。两档成本的近两年对照均由 14 仓领先。2024 年独立压力窗中，14 仓最大回撤为 51.74%，高于 12 仓的 45.94%。当前 14 仓策略类只支持历史回测，15 bp 的空头加仓上限组已开始原生回放。 [8 bp 连续账户对账](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/recent_two_year_8bp_comparison.json) · [2024 年压力证据](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/annual_2024_boost14_15bp_verified.json)

对仅管第 13、14 仓新多头的 3 倍总名义敞口限额复核原生成交。2024 年压力窗的两笔相关亏损单 ETH 和 ONG 在入场时均未达到 3 倍。近两年的独有大额赢家在两个成本档均可保留，但原路径会筛掉其他盈利单。该规则未进入资金账户，保留同根 K 线敞口上下界和引擎成交顺序。 [逐笔筛选及引擎证据](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/marginal_gross_native_order_result.json)

将「14 仓＋空头累计加仓上限」原样登记到 2024 年全年，保留原有单边 15 bp、1,000 USDT 起始资金及 3 倍逐仓。通过固定引擎的回调预检，沿用原 2024 年分块回放器并等待近两年两档完成对账。全年对照将记录累计收益、五分钟最大回撤、大额盈利及已观察到的 GMT 空单路径。 [年度冻结及预检](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/short_rebuy_cap_2024_preflight.json)

把独立上市空头 A05 的辅助净值时钟与原生 NFI 14 仓对齐。两档原生路径在 287 个上市意向的时点都有空槽，但 A05 在两个可重叠的 NFI 最大回撤段均为空仓。其连续辅助账户最大回撤 40.79% 并停机，档案到 2026 年 9 月 6 日结束，覆盖不到 10–11 月的完整 NFI 峰谷。组合空头对回撤和净值的影响仍缺全窗原生证据。 [独立账户时钟与槽位检查](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/listing_sleeve_overlap_result.json)

BTC 下跌日相关性门槛命中 2024 年四笔压力多单，原路径至谷底合计亏损 267.65 USDT。对近两年 14 仓独有的自然平仓，门槛同时筛掉单边 15 bp 的一笔和 8 bp 的三笔大额盈利，未进入资金账户回放。 [逐笔冻结筛选](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/downside_overlap_result.json)

对两档 693 个完整 UTC 日的原生账户进行配对增长复核。14 仓相对 12 仓的净值增长优势为 +9.13% 和 +8.29%，把两档同样五个最高贡献日的差值置零后，分别变为 −0.23% 和 +0.08%。按平均 14 天区块进行 20,000 次重抽样，两档相对增益同时为正的比例为 98.65%。少数日敏感性保留为归因证据。 [配对日度证据](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/paired_nav_robustness_result.json)

对五个最高贡献日的原生成交归因显示，首仓路径不同的仓位贡献了两档合计增量的约 96% 和 95%。2026 年 6 月 4 日两档的主要贡献均来自 INJ 和 DOT。空头加仓上限组在 2025 年 8 月 9 日首次拒绝 USUAL 562 的第三笔入场，拒绝前的 151 条首仓放大记录逐字一致，后续 USUAL 路径待完整账户核对。 [集中日期逐笔复算](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/paired_nav_top_days_result.json) · [首次预算拒绝](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/short_rebuy_14_first_block_receipt.json)

将原登记的 1,060 天不重置连续账户纳入 15 bp 执行队列，验证 2024 年的 366 天币池、1,488 份行情指纹和 186 个合约市场档位与独立年度一致。先完成近两年空头上限和 2024 独立上限，再回放跨 2024–2026 的 12、14 仓账户，比较全年压力、跨年持仓、账户净值与大额盈利。8 bp 计划保留，等待新的完整账户结果。 [原生输入绑定](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/continuous_november_2024_prefix_preflight.json)

币安官方聚合成交复核四个贡献集中日的首仓案例。原始订单量最多占入场五分钟成交的 0.356%。2026 年 6 月 4 日 DOT 在第 2.143 秒后不再触及回测原限价 1.011 USDT，延后 5 秒后接续三分钟最低成交价 1.013 USDT。用延后 5 秒主动买入成交作为价格代理时，15 bp 的原订单入口相差 +31.86 bp。盘口深度、报单时钟及真实成交仍未验证。 [价格和容量](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/top_day_execution_result.json) · [延迟原限价](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/top_day_delayed_limit_result.json)

同样的原限价延迟检验覆盖五个增益日内 14 仓独有的全部 23 个费率成交案例。延后 5 秒后，15 bp 有 3/10 笔、8 bp 有 4/13 笔在配置的三分钟内缺少足量对手方向成交。两档各五笔大额赢家均观察到足量成交。 [五日多空执行检查](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/top_days_all_entries_result.json)

「14 仓＋空头加仓上限」近两年 15 bp 组完成 199,872 点独立对账，净收益由 +3,574.95% 升至 +3,993.63%，最大回撤保持约 24.94%，大额盈利仍为 146 笔，大额亏损由 5 笔增至 6 笔。NEAR 空单净亏由 5,766.03 USDT 降到 999.88 USDT，FARTCOIN 则由净赚 224.41 USDT 变为净亏 1,103.34 USDT。15 bp 通过冻结准入，8 bp 已启动，等待 2024 年独立压力复验及其后的连续长窗。 [15 bp 完整账户](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/short_rebuy_14_wallet_15bp_verified.json) · [原生订单归因](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/short_rebuy_14_wallet_15bp_attribution.json)

15 bp 上限组的 FARTCOIN 和 NEAR 分别先减掉 99.86% 与 99.84% 的仓量，最后的止损只处理剩余部分。五笔在首次拒绝后的下一根开盘估算平仓，合计净损益多 123.14 USDT，但大额亏损从 3 笔增加至 5 笔，未入新账户。把原两版相同 NEAR 首仓的净损益差从终值差中扣除，剩余差额为 −579.34 USDT。 [逐笔退出与敏感性](../../../freqtrade/research/crypto/nfi80_extended_windows_20261126_v1/first_cap_exit_result.json)

非跳跃残差波动在近两年 99 个共同周中，15 bp 空头平均净机会为 +1.704%，超过全部残差波动的 +0.726% 和原始价格波动的 +0.851%。两档的空头均值和大额盈亏频率通过，多空共用的全截面 Rank IC 门槛未通过。将冻结因子延伸至 2024 年 52 个共同周，单边 15 bp 的空头均值为 −0.145%，旧窗口未复现增益，未进入资金账户。 [近两年与 2024 年原生筛选](crypto_diffusive_residual_20261126_v1/README.md)

同星期收益选币完成 2024–2026 年 1,057 个共同日。近两年含资金费 Rank IC 为 +0.01025，低于前日反转的 +0.04760，2024 年为 −0.00815。单边 15 bp 的全窗多头和空头平均净机会分别为 −0.388% 和 −0.349%，8 bp 同样为负。多空均未通过原账户准入。 [同星期因子与原生输出](crypto_weekday_seasonality_20261126_v1/README.md)

把七日主动买卖成交额差加入 NFI 原标签和价格模型，2024 年训练后在归档 12 仓的 2025–2026 连续账户验证。在主窗按每年同笔数选评分前四分之一，归一化成交额差的 15 bp 和 8 bp 组分别抓到 69 和 71 笔大额赢家，同档标签基准均为 72 笔，价格对照为 72 和 74 笔。训练阈值及各年原生 Rank IC 均未达到晋级条件。 [实际 NFI 首仓与因子证据](nfi_signed_flow_entry_20261126_v1/README.md)
