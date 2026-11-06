# 多来源研究与适配说明

本轮按用户补充要求采用论文、GitHub、YouTube 量化博主及其博客/公开代码。可信度取决于原始规则、数据、代码和可核验结果，不以论文身份、粉丝数或收益截图作准入依据。完整筛查清单与实际阅读深度见 `source_catalog.json`：9 篇论文线索、4 组作者/博主来源。未获取全文的条目只按摘要/元数据筛查，不声称全文复现。

## Nick McCullum / freeCodeCamp：HQM

[课程发布页](https://www.freecodecamp.org/news/algorithmic-trading-using-python-course/)、[YouTube 视频](https://www.youtube.com/watch?v=xfzGZB4HhEE)、[配套 GitHub](https://github.com/nickmccullum/algorithmic-trading-python)。固定提交 `e1e3c2e586188a9222d3de61849cfeef29d3d28a`，阅读完成版 quantitative momentum notebook。已读取发布页与源代码；没有声称观看完整视频或取得完整字幕。

规则为 12、6、3、1 个月价格收益的横截面百分位排名均值。本地先按发行人聚合股类原始收益，再按共同可用样本计算排名。完整自然月窗口包含最近月；不是跳过最近月的 12-2 动量。匹配对照 M12_PRICE 只保留 12 个月价格收益，其他约束一致。

源 notebook 的 sort_values 未赋回/未 inplace，截取 [:51] 与文字前 50 不一致，仓位循环遗漏最后一行。本地依据文字排名意图修正这些缺陷，统一使用冻结的前 20 发行人、每家 5% 原生账户合约；不能声称逐行复现其运行结果。课程为教学用途，其测试 API 数据不是收益验证。固定树未发现 LICENSE：仅研究公式，不复制或执行其代码；本地实现为独立公式实现。

## Andreas F. Clenow / Teddy Koker：回归动量

[作者 CMT 2025 幻灯片](https://cmtassociation.org/wp-content/uploads/2025/01/Clenow-Using-Momentum.pdf)、[Koker 的股票方法说明](https://teddykoker.com/2019/05/momentum-strategy-from-stocks-on-the-move-in-python/)。原生文档读取器读取幻灯片文字；第 4、12、14 页仅有图形的读取失败保留在回执，另渲染并人工视觉检查这些页及公式第 15 页。

本轮固定 90 个收盘价，对 log(price) 做含截距 OLS，以作者公式 `(exp(252*b)-1)*R²` 为分数；省略百分比倍率 100 不改变排序。负斜率保留负号，平坦价格拟合度记零，缺失必要收益窗口不补齐。匹配对照 SLOPE90 不乘 R²。

Koker 示例 `(1+b)^252*R²` 与作者幻灯片的指数年化、减一不同；以作者公式为准并在测试中区分。90 日窗口取股票方法说明。本轮只复现因子组件，在统一月度、等目标权重、现金账户里比较；未复现完整周度 ATR 仓位、均线过滤或幻灯片的多资产配置。查看收益前与纯斜率对照秩相关超过冻结 0.99 阈值，CLENOW90 只保留诊断，不计独立新 Alpha。

## Ang / Chen / Xing：下行 Beta

[NBER 2005 完整稿](https://www.nber.org/system/files/working_papers/w11824/w11824.pdf)，DOI `10.3386/w11824`；发表于 RFS 2006，DOI `10.1093/rfs/hhj035`。原生读取全部 53 页，依据公式 5 和第 4.2/4.3 节。

过去 12 个完整自然月的股票总收益减 RF，对市场超额收益计算条件协方差/方差；条件为市场低于该窗口的市场收益均值，而不是低于零。截面先剔除波动率最高 20%（向上取整），再选择下行 Beta 高的股票。匹配对照 BETA80 使用完全相同池的无条件 CAPM Beta。波动率为同窗口 log 总收益样本标准差。

论文主要事后风险与收益关系不能直接充当预测证据；过去下行 Beta 单独预测弱，采用文中事前检验的波动率过滤方向，完整公开本地月度、价格门槛、等权和股票池差异。French 官方日度市场/RF 文件固定 202609 CRSP 数据版本，仅作风险估计输入；不是个股级 CRSP 原样复现。

## 其他量化博主来源

- [QuantPy 频道](https://www.youtube.com/channel/UClT4BTqePQDxFHsnrSWQ8Wg) 与 [TheQuantPy/youtube-tutorials](https://github.com/TheQuantPy/youtube-tutorials)，提交 `b9d580072d79d69c7429a9ac62124ba8d6122a0d`。核对 README、MIT 许可、完整文件树；期权/波动率/衍生品教学需要不同数据和账户契约，本轮暂缓。`github.com/quantpy` 是另一个账户，不能混为该博主。
- [Chad Thackray 的 regime-switching-2025](https://github.com/ChadThackray/regime-switching-2025)，提交 `1bdc7520a6f28c04119bfefa1b4ef39069c33e5e`，MIT。阅读配对、回测及 regime 模块。BTC/ETH 小时级双边 OU/RL 需要资金费率和加密资产契约，不能并入本轮美股现金收益排行；训练奖励不作为盈利证据。

## 统一数据与证据边界

本轮继承冻结的历史发行人/财报可得性样本、公司行动及原生账户合约。价格动量使用发布者拆股调整价格，风险估计与标签使用总收益调整价；未知非普通公司行动对应收益设为缺失，完整窗口要求传播缺失。名义价格门槛为 $5，每月共同池 84–426 个发行人，样本覆盖的季节变化保留。已有 volume=0 的执行 CSV 不可用于 Amihud 因子，因此不以假成交量补齐。

全部方案在本地 independently implemented native Registry 模块和原生 SignalEngine 中执行。因子 IC 是毛收益标签诊断，账户收益另含手续费、滑点、整股、结算及行动；二者不混称。股池/身份/退市、数据修订、预热及未覆盖公司行动、税务、容量和未来独立样本仍有边界。未知到账日的应收款不用于买入，毛额/零估值分别报告；未解决重大行动中止账户并保留 UNKNOWN。

原文下载、固定提交文件、文档读取结果和数据文件分别由 `web_sources.json`、`github_sources.json`、`document_receipts.json`、`market_source.json` 固定散列。三项候选在 `protocol.json` 冻结，随后生成 `prepared.json`、独立目标预检查和原生回测；不根据结果更改方向、窗口、权重、门槛或候选。

账户买入使用整股，但公司行动可产生零股权利，例如 GE 分配 GEV。本轮继承冻结模型：按生效日视为交付，次日按滑点开盘价出售交付增量；拆股现金替代也按已披露模型估值。这些是建模处置，不是已核实券商零股成交或实际现金替代价。独立核验以行动日持仓及比例还原权利，检查零股出售由该权利解释、买入整股、逐笔费用及滑点。不得将“整股账户”简写误读为无任何零股建模。
