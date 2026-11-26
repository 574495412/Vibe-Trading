"""Report the completed native stock/gold comparison and retained rejection."""
from common import HERE,read,save


def main():
    r=read(HERE/'results.json');inputs=read(HERE/'input_verification.json')
    names={'stock':'原股票多因子','gold':'黄金80%预算','gold_trend':'黄金10月趋势','mix':'股票＋黄金固定各半','mix_trend':'股票＋条件黄金各半','benchmark':'2800.HK'}
    lines=['# 港股股票多因子与黄金：原生配置研究','',
        '24 个主账户和实际 initial bench 全部完成，另有 1 个原生审计预跑。两个新混合组合均未通过冻结门槛。2021-01-04 至 2026-09-30，标准成本下原股票组合年化 12.82%、最大回撤 13.56%；固定股票／黄金组合为 8.73%／13.00%，带黄金趋势的组合为 6.11%／12.95%。回撤改善很小，收益损失明显。压力成本下两个新组合仍落后股票控制。', '',
        '| 策略 | 标准年化 | 标准最大回撤 | 压力年化 | 压力最大回撤 |','|---|---:|---:|---:|---:|']
    for policy in names:
        a=next(a for a in r['accounts'] if a['policy']==policy and a['cost']=='standard' and a['claim']=='zero')
        b=next(a for a in r['accounts'] if a['policy']==policy and a['cost']=='stress' and a['claim']=='zero')
        lines.append(f"| {names[policy]} | {a['calendar_cagr']:.2%} | {a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {b['max_drawdown']:.2%} |")
    lines+=['','![实际原生净值和回撤](native_results.png)','',
        '同一 HKD100,000 原生现金账户内执行股票、黄金和现金目标，没有将两个独立策略的回测收益算术混合。原股票分数仍为固定十股、动量及低总波动组合，Top3、每次最多替换一个实际持仓，目标预算80%。固定混合为40%股票、40%黄金；条件混合仅在黄金完整10个月末均线趋势为正时投入其40%预算，其余留现金，不把空缺再归一。2800 是100%预算的独立市场参考，不能称其与股票控制敞口相同。', '',
        '标准综合研究费50bp／最低HKD15、滑点10bp，压力全部翻倍。沿用真实日期T+2、原有股息／FX可得性与未知应收情景；不宣称是经纪逐项账单。容量仍为前一真实交易日成交量0.1%，原生部分成交同时约束买入和卖出，余单取消，到下次计划决策重算。没有提高参与率。', '',
        '## 完整退出与控制匹配','',
        '所有方案统一在最后一个自然月停止新买入，并在其22个实际交易日逐日给零目标，按当天可支持容量尝试减仓；结束仍不能清仓则原生失败。这个规则在新收益出现前已冻结。24个账户均清仓完成，没有用期末过量成交“补齐”结果。69个普通月末决策加退出尝试共90个执行日，不是将每日预测与月度调仓混淆。', '',
        '该退出合同与旧研究只在终点清仓不同，所以本表使用新跑的同合同控制，不把旧 headline CAGR 当本表分母。四条股票控制在退出活动前、截至2026-08-31的收益、NAV和回撤与旧控制精确一致（1,390个交易日）；预跑与正式同案6项金融文件逐字节相同。此证据也覆盖了新增整手模块对原股票路径不产生变化。', '',
        '## 实际敞口与经济结果','',
        '| 标准成本／zero | 平均股票占NAV | 平均黄金占NAV | 平均全部持仓占NAV |','|---|---:|---:|---:|']
    for policy in names:
        a=next(a for a in r['accounts'] if a['policy']==policy and a['cost']=='standard' and a['claim']=='zero')
        e=next(x for x in r['exposure'] if x['key']==a['key'])
        lines.append(f"| {names[policy]} | {e['stock_mean_NAV_weight']:.2%} | {e['gold_mean_NAV_weight']:.2%} | {e['total_mean_NAV_weight']:.2%} |")
    lines+=['',
        '目标预算不等于实际投入。减半后的股票槽位预算受整手、资金和结算约束，一些高价股票不能买入；剩余 NAV 还包括现金及应收，不等于可即时花用现金。收益差不能全部归因于资产相关性或因子预测。', '',
        f"退出活动前，同期股票和黄金两个标准控制的原生账户日收益相关系数约 {r['stock_gold_native_daily_return_correlation_before_exit_campaign']:.3f}。这是已观察窗口的实现相关性，不是未来低相关承诺。联合门槛要求两成本、两原有应收情景下，相对股票控制均提高CAGR且回撤不加深；两个组合均失败，不改权重、均线、预算、股票池或退出窗口挽救结果。", '',
        '| 描述性补充：候选减股票控制 | 成本 | CAGR差 | 4项局部比较调整的95%区间 |','|---|---|---:|---:|']
    for x in r['uncertainty']:
        v=x['result'];ci=next(a for a in v['intervals'] if a['family_size']==4)
        lines.append(f"| {names[x['candidate']]} | {x['cost']} | {v['cagr_spread']:.2%} | [{ci['cagr_spread_lower']:.2%}, {ci['cagr_spread_upper']:.2%}] |")
    lines+=['',
        '上述为补充描述性推断，未新增事后晋级门槛。由实际原生NAV形成69个月净收益，调用原生 paired_block_bootstrap：6月循环区块、100,000次、种子20261111，局部族4项。不是新交易模拟、独立样本外或全部历史搜索校正。', '',
        '## 报价与按日期整手','',
        f"只补齐2840缺少的2020–2022原始年行情，新增3次市场请求；2023–2026及Yahoo对照复用缓存。统一得到 {inputs['gold_source_rows']} 行黄金历史、1,413行共同执行输入。1,154个有真实成交量的跨源重合日，收盘价相对差为0、成交量中位比为1，未用NAV代替交易价格或前填缺失价格。月末趋势由原生monthly_trend生成，独立标量规则与未来价格扰动复核通过。", '',
        '黄金旧整手并非一直1股：[2020发行人公告](https://www1.hkexnews.hk/listedco/listconews/sehk/2020/0331/2020033100907.pdf)明确2020-04-24由10股减至5股，覆盖本研究开仓前；[2025公告](https://www.spdrgoldshares.com/media/GLD/file/SPDR_Notice_2025-Board_lot_and_Multi-Counter_enhancement_EN.pdf)明确2025-06-30由5股减至1股。2025公告页面1的星期文字有误，采用页面2明确日期及星期一的时间表；原生read_document回执保留。公告日按香港日终加1小时作保守可用性模型，不称历史推送认证。', '',
        '本地新增 `backtest.engines.hk_lot_reductions`，通过原 GlobalEquityEngine 支持显式、带来源字节的按日期整手缩减。仅接受新手数整除旧手数；默认空列表关闭。实际执行日才切换取整，永不改变持仓股数、价格单位或现金，也不提供一般拆股或新增奇零股转换。此前引擎源码与工作流文档均已归档，旧实验散列没有改写。', '',
        f"逐笔核对 {r['actual_gold_fill_lot_checks']} 笔黄金成交整手，生效后实际出现 {r['actual_post_reduction_non5_multiple_fills']} 笔非5股倍数成交，证明新日期分支被真实回测使用。每个容量裁剪决定、逐日现金／股数／费用／目标／NAV与期末持仓均核对。没有把每手单位变化当作5倍收益。", '',
        '61项针对性与引擎回归测试通过（整手／容量31、全局权益引擎30）。初稿引用不存在的引擎interval属性，以及技术用例未给完整结算日和未区分已移位目标面板的错误均在账户前修复，失败日志保留；未按收益调整金融规则。', '',
        '## 原生工作流与边界','',
        '沿用本地0.1.18原生 Registry／已完成factor_analysis分数、supported SignalEngine、hypothesis/config、backtest、link及真实SQLite initial bench。底层股票分数未改，本轮不新增交叉截面因子检验；复用45条原生诊断回执。黄金趋势是单资产配置规则，不能伪造五个资产来过IC工具门槛。本地股票＋黄金各半及计划退出是研究适配，不是[Faber原作者示例](https://mebfaber.com/timing-model/)或上游官方盈利策略的收益复现。', '',
        '标准／压力下每个策略的gross／zero共12对、各8类金融文件逐字节一致，情景是重复路径而非独立样本。24条主bench加1条审计预跑bench分别读回；31个本批研究克隆已disabled。两项混合候选假设rejected，其余是对照。原始创建回执、按策略修正的描述性仓位元数据及实际金融输入均可查。', '',
        '本轮没有新增分红补数。既有十股行业结构、股票整手与股息支付／托管模型、当前发布商版本、数据修订及未知行动限制继续保留；不能把已观察历史称作独立样本外。本轮未新增X正文、YouTube或抖音字幕。没有订单、部署、运行服务、经纪模拟账户、提交或推送。', '',
        '证据：[冻结规则](protocol.json) · [输入审查](input_verification.json) · [完整账户及审计](results.json) · [来源公告读取](primary_read_receipt.json) · [预跑旧股票路径一致](stock_prefix_parity.json)。运行verify.py核对封存。总体港美股高收益／较好回撤目标未完成。','']
    (HERE/'README.md').write_text('\n'.join(lines))
    save(HERE/'progress.json',dict(previous_goal_turn='progress',previous_evidence='Causal ridge native6 successes,2 retained UNKNOWN failures,18 diagnostics sealed',
        current_goal_turn='progress',current_evidence='Gold source intake,dated native lot module,61 tests and24 primary +1 smoke native benches with actual account audit',
        candidate_verdict='Both stock/gold mixtures rejected; actual sleeves underfill due to lots, cash and capacity. Do not overwrite this failure.',
        broader_goal_complete=False))
    print('REPORTED24 primary +1 smoke native benches;both mixtures rejected;no new dividends;goal incomplete')


if __name__=='__main__':main()
