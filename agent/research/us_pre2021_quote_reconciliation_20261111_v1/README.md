# 2020年末队列的报价核对与原生历史入口

本批把17根异常柱恢复为有来源的**条件候选**，并恢复CBS→VIAC→PARA的同一Class B股份历史。保持505个原成员后，候选日线为495,773条，比上一批增加1,655个实际日期；全窗口结构完整序列从451个增加至458个。所有505个数据框通过原生LocalDataLoader读回。**尚未完成策略回测准入，没有新增收益账户或bench。**

窗口仍为2019-01-01～2022-12-31，成员仍是2020年末冻结队列。没有用2022年股票池替换，没有删除后来退市或缺失的成员；旧账户、失败、原始CSV和封存文件不变。

## 17条观察值候选如何形成

CAT、CVS各一条、COO两条及ROP一条，只替换5根柱的高低价。VIAC在2020-06-05～06-22的12个交易日为全零记录，另使用原冻结GitHub发布包的完整OHLCV记录。替换字段均来自实际记录，不使用其他价格的极值、插值或平盘。其余日期及未选字段逐项保持原值。

引用的是既有发布包的名义价格候选与原始发布子集；两份实际文件分别与旧checkpoint的SHA完全一致。该包关于供应商价格单位、构建版本和成交量的原有研究假设仍保留，不能从数值匹配推导交易所原价认证。VIAC使用包内SKYD历史标签映射到旧PARA／VIAC的候选数据，单位系数为1；没有读取或解除隔离当前不同发行人的PARA报价文件。

完整正价格重叠最少525个交易日，逐项报告收盘价、float32序列化误差及不匹配日期。VIAC的525个正价格重叠中520个落在该误差范围内，其余5个继续披露，不按收益筛选或隐藏。价格重叠不是永久身份、分红、容量或源版本的独立认证。17条修正属于支持性输入情景，未据此将证券或账户晋级。

## 同一股份与代码复用

[2019年发行人完成公告](https://ir.paramount.com/news-releases/news-release-details/viacomcbs-announces-completion-merger-cbs-and-viacom)和[原始SEC年报](https://www.sec.gov/Archives/edgar/data/813828/000081382820000013/a2019k.htm)确认CBS为存续公司，原CBS Class B股不变，2019-12-05改以VIAC交易。旧Viacom股的0.59625转换比例不能应用到CBS股。原生拼接仅使用CBS在生效前的234条记录，剔除出有效区间外的152条零值；这些零值原文仍保存。

[2022年发行人公告](https://ir.paramount.com/news-releases/news-release-details/viacomcbs-unveils-new-company-name-global-content-slate-and)确认Class B在2022-02-17开盘改为PARA；PARAA是Class A，PARAP是优先股。本轮原生取得219条改名后PARA记录。中间VIAC的555条条件候选加两端后，原生`compose_ticker_lineage`恢复1,008个交易日，CIK0000813828与原2020成员对应。

日期可用模型仍是发行人发表日期的纽约日末加一小时，不是历史分发认证。2022年SEC文件签署于2月18日，晚于生效日，未把这份晚披露文件假装成2月17日开盘前已知公告。部分发行人／OCC原始HTTP请求403、web读取超时均保留；原SEC年报的完整HTML取得200，发行人完成公告及改名稿通过web读取，事实笔记与传输路径明确分开。

另根据[Garmin转到NYSE的公告](https://www.garmin.com/en-US/blog/general/garmin-announces-move-to-new-york-stock-exchange/)及[Host转到Nasdaq的公告](https://ir.hosthotels.com/news-releases/news-release-details/host-hotels-resorts-announces-transfer-nasdaq-stock-market)，确认原Sina GRMN、HST序列的起点与转板日一致，不能当作IPO日。两者2020成员CIK与已核对2022封面身份一致，接入整份已取得的Longbridge NoAdjust文件，共增加1,202个日期；成交量与旧Sina来源的差异仍在原逐项对照中。没有混拼柱内字段，也未认证Sina内部重置原因。VIAC两端另增加453个日期，两部分合计1,655。

## 新增原生入口及实际失败边界

原Sina JSONP、定点Longbridge以及另一个Sina压缩端点都返回同样异常，定点重试未修复行情。同一生产者的两个端点不能算独立来源。

新增本地原生选项`backtest.loaders.sina_loader.DataLoader(history_backend="compressed_raw")`，以现有AKShare 1.19.1内的已审阅解码常量和mini-racer 0.14.1读取静态历史；固定解码常量SHA为`a42a1b100f70c858666ba74d9855a34e5b2a584c45e987e08eeaedf8d70b7167`。解码代码从已安装文件的AST字面量读取，哈希变化拒绝执行；只将下载的编码字符串当作函数参数，不执行下载脚本，也不请求或应用前复权参数。输入有格式、大小、时间和内存约束。

独立缓存名为`sina_compressed_raw_v1`，默认JSONP入口保持原有行为。新入口显式使用项目OHLC校验，原始解码记录与过滤后的结果分开保存。9个固定请求中7个取得窗口内历史；COO、ROP仍缺窗口内记录。第一版尚未调用OHLC过滤的原生结果保留；第二版用完全相同源字节重新走真实原生加载器，在7个结果内识别并删除166条非法记录，包括CBS在正确代码期外的152条零值。过滤不是补数，不能据此认为这些日期可交易。

103项相关测试通过，覆盖默认接口、缓存分离、数据与代码隔离、依赖漂移、时间轴、数值及OHLC过滤。5个真实冻结JSONP对象重放后，默认原生路径输出逐项与旧文件完全一致；这是输入控制，不是账户财务等价或策略收益验证。既有[原生因子工作流](../../src/skills/factor-research/SKILL.md)与[策略工作流](../../src/skills/strategy-dev-manager/SKILL.md)仍为收益研究所有者；本轮扩展不是上游官方盈利策略。

## 剩余缺口按实际研究窗口判断

候选完整面板不再含这17条结构异常，但仍有47个序列在整个2019–2022窗口缺日期：24个缺开头、22个提前结束、CBOE有4个内部缺口。合法新上市的上市前空白不能补价格；提前结束须区分并购、改名和源断档，不能按末价或零价格前填。

原三因子基准元数据和准备实现要求253个连续交易日。首个决策为2020-12-31，对应所需最早会话为2020-01-02。当前候选有490／505个成员满足该**价格观察窗口**；24次决策合计11,730／12,120个股票月满足价格观察条件。10个2019年开头缺口不影响首个窗口；这并不改变完整数据范围或其他因子的预热要求，也不是因子有效性、可交易资格或缺失现金为零的证明。

首次窗口仍缺AEP、APA、BKR、CARR、CBOE、EVRG、HON、HWM、LUMN、OTIS、RTX、TT、VNT、VTRS、XRX。需逐项区分真实上市／重组预热与行情源缺口；APA的原2020 CIK和2022 CIK不同，不能仅按同代码拼接身份。拆股、分派、并购、现金到账及申报事件的身份时钟仍需核对，原生因子所需`cash_dividend`／`split_ratio`没有用0／1填成已知。本批尚未生成总收益因子面板、执行`factor_analysis`或创建收益账户。

## 证据与原版保留

旧批1186个封存文件逐项未变。当前Sina源码因本轮扩展变化，旧SHA对应的完整源码仍在原归档；新核验从旧归档恢复旧版本，不改旧manifest，也不要求工作区源码永远停在旧版本。其余旧外部引用均保持原SHA。17条替换值由独立检查再次读取原parquet核对，所有未选字段和日期不变；505个候选文件的495,773行另用逐行检查重算结构与覆盖。

本地Vibe-Trading版本0.1.18，HEAD `915f2713e2d5476a26663c69f32c5a9a1d4bea64`，工作区有既有修改。新入口、拼接与候选整合均为本地扩展。未创建TradeContext、下单、部署、改运行服务、提交或推送，凭据没有复制或修改。整体高收益／较好回撤目标仍在进行。

[17条字段与来源](observed_amendment_review.json) · [同股代码链](VIAC_lineage_review.json) · [505成员候选与47项日期缺口](cohort_candidate_review.json) · [实际观察窗口](research_window_requirements.json) · [独立核验](verification.json) · [旧记录完整性](prior_integrity.json) · [封存](completion.json)
