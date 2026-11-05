"""Render a repository research report from verified evaluation artifacts."""
from .register import HERE, read


def run():
    e = read(HERE / 'evaluation.json')
    normal = [o for o in e['outcomes'] if o['cost'] == 'normal']
    double = {o['candidate']: o for o in e['outcomes'] if o['cost'] == 'double'}
    labels = {'high_position_cash_improvement': '年度高点位置＋现金流改善（H/C）',
              'medium_trend_cash_improvement': '中期趋势＋现金流改善（S/C）',
              'medium_trend_high_position': '中期趋势＋年度高点位置（S/H）'}
    rows = []
    for o in normal:
        m = o['metrics']; dm = double[o['candidate']]['metrics']
        rows.append(f"| {labels[o['candidate']]} | {m['total_return']:.2%} | {dm['total_return']:.2%} | {m['max_drawdown']:.2%} | {m['holdout_return']:.2%} | {m['average_gross']:.2%} |")
    bm = normal[0]['SPY_metrics']; dbm = next(iter(double.values()))['SPY_metrics']
    rows.append(f"| SPY月度使用可用现金 | {bm['total_return']:.2%} | {dbm['total_return']:.2%} | {bm['max_drawdown']:.2%} | {bm['holdout_return']:.2%} | {bm['average_gross']:.2%} |")
    controls = [o for o in e['controls'] if o['cost'] == 'normal']
    control_rows = []
    for o in controls:
        m = o['metrics']
        if m:
            control_rows.append(f"| {o['strategy']} | {m['total_return']:.2%} | {m['max_drawdown']:.2%} | 完整模型筛选 |")
        else:
            control_rows.append(f"| {o['strategy']} | 未知 | 未知 | {o['failure']}；完整前缀截至{o['last_complete_session']} |")
    text = f"""# 中期趋势、高点位置与现金流改善：含成本筛选结果

三种预先冻结的组合在正常和双倍成本下均未通过研究筛选。全期收益、2025年以来留出段收益均低于SPY，四个日历分段均未跑赢SPY（2026年仅截至9月）。本批没有可晋级的新候选；没有新建模拟账户或打开实盘订单。

研究期2023-01-03至2026-09-30，共939个交易日，初始资金100,000美元。使用2022年末固定历史成员，包含退市和收购记录，不替换为当前幸存成员。前50个发行人各占目标2%，历史多股类分摊，月度决策后下一开盘交易，整股、已结算现金、无借款。正常交易费30bp、滑点10bp、每笔最低1美元；压力成本60/20bp。账户保留原30%现金股息税假设。它们是模型成本假设，不是用户券商历史收费凭证。

| 策略 | 正常成本累计收益 | 双倍成本累计收益 | 正常成本最大日回撤 | 正常成本2025年以来收益 | 平均实际股票敞口/NAV |
|---|---:|---:|---:|---:|---:|
{chr(10).join(rows)}

## 组合是否增加价值

相同共同可用范围内，单独现金流改善C累计79.69%；在其自身可用范围内为85.58%。两组加入S或H的现金流组合均更差。中期趋势S单因子的完整账户仍受GEHC分拆数据限制，不能把未知当成已经跑输。三组组合完整账户对SPY的失败已经明确，不需要等待这些对照补全才能淘汰。

S是126/21交易日端点的价格动量；H是当前收盘价与最近252次收盘最高值之比；C是同份年报中的年度经营现金流变化除以当期资产。每个组合均为两个事前固定排名的50/50，未按收益修改权重、方向、窗口或前50名规则。

45期内，S/H排名得分相关性的中位数为0.604；S/C为0.047，H/C为0.045。后两组的低相关没有带来更高收益。H包含当日收盘，等于1的共同范围发行人数每期0至110家；这符合原定义，保持平均并列排名及CIK排序规则，没有事后增加打破并列的预测信息。

三个组合平均实际股票敞口约67%—75%，明显低于SPY约100%。现金结算和DAY订单未完成会影响持仓，较低回撤不能直接解释为更强选股能力。预注册的同目标仓位SPY在本批仍为100%，不是实际敞口匹配。此前另一批组合的零费用与结算后补买诊断也不能冒充本批的反事实结果。

21交易日成对区块、2,000次抽样、种子20261105、三候选Bonferroni调整的描述性区间均落在负超额对数增长一侧。这个区间只针对本批三个候选，不覆盖整个自适应研究历程的多重尝试，也不是新的独立样本外证据。

## 对照结果（正常成本）

| 对照 | 累计收益 | 最大日回撤 | 状态 |
|---|---:|---:|---|
{chr(10).join(control_rows)}

## 数据补齐、近似与核验

新增18只证券的36份Nasdaq响应已保存；继承既有原始发布包、SEC年度披露、价格单位和证券生命周期证据。BDX现金股息采用已核对的名义派息额，不把行情包经调整的历史分红直接当作到账现金。

整数拆股、WRB/AMCR碎股，GE/FDX分派及固定现金并购沿用声明的近似。本批补上ATVI每股95美元固定应收款、HES换1.025股CVX、CMA换1.8663股FITB；换股取得的权益与直接持有的后继股票相加，并按既定下个交易日开盘出售模型及结算时间处理。实际券商交付时刻未知，固定现金应收款没有擅自成为可用购买力。WRK继续使用收盘后完成事件的已核对顺序。

将尚未确认到账的现金、碎股及建模换股权益置零后重新走完整账户路径，正常成本H/C、S/C、S/H累计分别为16.24%、37.34%、5.86%，仍低于SPY。与标准模型相差1.29、2.69、4.28个百分点；这是特定压力情景，不是所有可能交付和再投资路径的严格上下界。

独立复算67,230个价格因子状态、675个目标配置及340,875个权重。60个账户场景含44个完整模型结果与16个保留的不完整前缀；独立核对42,668个日状态和81,731笔普通模型成交，并核对8条基准路径（4条不同的原生基准，压力情景重复对照）。独立核对通过说明算术一致，不等于外部报价或券商交付已认证。

已有5项特征测试通过；新增1项行为测试验证换股权益不会覆盖直接持有的后继股票，且出售后需等结算才可用现金。对所有完整场景进一步核对了日历分段、留出段收益和实际敞口均值。

## 边界与后续

当前样本的历史结果已经反复用于研究方向选择，2025年以来的分段是历史留出诊断，不是全新未见样本。价格来源、固定2022成员和行业、年度财务时滞、公司行动交付近似均限制外推；完整原生公司行动执行一致性尚未声明通过。小额不确定性未阻挡首轮筛选，也没有被隐藏。

累计研究21种组合，尚未找到符合既定目标的新组合。本批保留失败，不继续改变这三个组合的权重或窗口。下一阶段应先研究相对SPY的组合构造差异，例如市值集中度与等权持仓的影响，再决定是否注册新的互补机制；这只是后续研究问题，尚未形成或验证新策略。

本批状态与旧模拟盘准入分开：旧观察进程仍存活，18份受保护策略与执行文件保持原哈希，真实订单关闭。历史模型收益不是实盘盈利。

## 可复核入口

- [事前冻结协议]({HERE / 'protocol.json'})
- [完整机器可读评价]({HERE / 'evaluation.json'})
- [目标及因子独立核对]({HERE / 'formation/verification.json'})
- [60个账户独立账本核对]({HERE / 'screen_audit/verification.json'})
- [公司行动模型及来源]({HERE / 'screen_policy.json'})
- [未改写的原始注册检查点]({HERE / 'registration_checkpoint.json'})
- [完成封存及文件哈希]({HERE / 'screen_completion.json'})

初始README.md保留注册时的历史状态；当前完成结果以本报告及screen_completion.json为准。
"""
    with (HERE / 'screen_report.md').open('x') as out:
        out.write(text)


if __name__ == '__main__':
    run()
