"""Report reconciled native account results, without changing decision rules."""
from common import HERE, read


def main():
    r=read(HERE/'results.json')
    lines=['# 原生 HRP 配置：未改善原组合收益','',
    '沿用原固定2022美国495股＋8个仅执行用继受证券、USD10,000、',
    '2023-04-03至2026-09-30、整数股无杠杆现金账户与结算、全部现金分红排除口径。',
    '保留原Top10/drop1选股和0.5–1总仓位预算，仅改变入选股票的权重配置。','',
    '| 原生账户 | 成本 | 扣费日历年化 | 最大回撤 |','|---|---|---:|---:|']
    for a in r['accounts']:
        lines.append(f"| {'原组合' if a['policy']=='baseline' else 'HRP配置'} | {'标准' if a['cost']=='standard' else '双倍'} | {a['calendar_cagr']:.2%} | {abs(a['max_drawdown']):.2%} |")
    lines += ['',
    'HRP降低了该历史窗口的回撤，但收益明显下降，未达到50%年化／25%最大回撤目标。',
    '保留失败；不在看到结果后修改链接方式、回看窗口、最低样本、选股或仓位预算。',
    '这里是已经多次观察过的固定研究样本，不是独立样本外或交易资格。','',
    '## 方法与实现归属','',
    '研究开始前查阅项目factor-research和strategy-dev-manager工作流。项目版本0.1.18，',
    'HEAD为915f2713e2d5476a26663c69f32c5a9a1d4bea64。主配置函数是项目已有的',
    '`src.quantlib.portfolio.hierarchical_risk_parity`，与HEAD字节一致。',
    '新增`backtest.loaders.hrp_inputs`及本地SignalEngine接入属于本地研究扩展，',
    '不将其称为上游盈利策略。','',
    '参考实现固定为[PyPortfolioOpt声明版本1.6.0的MIT源码](https://github.com/PyPortfolio/PyPortfolioOpt/blob/a6638d2e06dae6f444fd022cfd4b3c528902a85b/pypfopt/hierarchical_portfolio.py)。',
    '默认single链接、样本协方差和returns模式未取整相关矩阵，按字母排序输入。',
    '每次仅使用决策日及之前253个收盘构成252个简单收益，按全部入选股票共同有效日',
    '删除缺失或已有非普通事件日，至少126个共同观察；不删除股票、不填零、无等权回退。',
    '输入为既有纯拆股／除全部现金分红价格指数，是风险代理，未认证完整公司行动经济收益。',
    '没有新增专项分红、公司行动或市场数据请求。','',
    '12组独立权重计算与固定参考源码一致，最大误差6.94e-17；',
    '3个历史截点原生窗口、独立逐日计算、未来扰动和截断检查通过。',
    '保留了旧仓库标签404、加载函数名错误及复制元数据残留的技术预检记录；',
    '修正均发生在四个新资金账户运行前，经济参数没有变更。','',
    '## 实际运行与核验','',
    '四个账户均经hypothesis／config／SignalEngine／真实原生backtest／link，',
    '读取实际成功状态、回执和SQLite中的4条initial bench；隔离研究克隆全部disabled。',
    '新规则是组合配置而非股票预测信号，新增Registry因子和factor_analysis调用均为0。',
    '固定源码中的三个纯数学方法仅用于独立权重审计，没有外部资金模拟器。','',
    '两个成本版本的基准均与既有基准在equity、positions、target_positions、fills四份',
    '资金文件逐字节一致。168次真实funded selector调用核对原生成交、持仓、当期开盘、',
    '可用现金与开盘权益；84个HRP窗口及配置与独立参考计算一致，12次实际状态的',
    '未来扰动／截断检查一致。实际成交、费用、结算、现金、NAV和最终清仓独立复核通过。',
    '全部24项相关测试通过。','',
    '每次选择使用实际可买入后的持仓，因此HRP配置导致的整数股或资金不足可以影响',
    '后续drop1成员；没有强行使用原组合未来持仓。原总预算相同，并不保证实际敞口相同。',
    '标准佣金每股0.003美元、最低1美元、滑点0.001；压力版本三者均翻倍。',
    '日历年化由完整账户起止日计算，与原生252交易日annual_return分别保存。','',
    '本轮未产生达标候选；新闻全历史原文采集仍在独立任务中进行，',
    '其来源完整度、语义关系和收益证据不能由本配置实验代替。',
    '无订单、部署、运行服务修改或共享账户修改。','',
    '证据：[冻结协议](protocol.json)、[结果](results.json)、',
    '[原生运行](native_accounts.log)、[实际bench](final_bench_readback.json)、',
    '[测试](test_receipt.json)、[预检](preflight_results.json)。','']
    (HERE/'README.md').write_text('\n'.join(lines))


if __name__=='__main__':main()
