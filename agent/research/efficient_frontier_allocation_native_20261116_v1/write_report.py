"""Report completed native accounts; no economic rule changes."""
from common import HERE, read, save, sha


def main():
    result = read(HERE/'results.json')
    labels = {'baseline': '原组合等权', 'max_sharpe': '最大夏普配置', 'min_volatility': '最小方差配置'}
    lines = ['# 原生有效前沿配置研究', '',
        '本轮只改变已入选股票的权重。固定2022美国495股＋8个执行继受证券，',
        'USD10,000，2023-04-03至2026-09-30，877条NAV，42次月度决策，',
        '整数股、现金结算、无杠杆；全部现金分红排除。保留Top10/drop1和原0.5–1预算。', '',
        '| 原生账户 | 成本 | 扣费日历年化 | 最大回撤 |',
        '|---|---|---:|---:|']
    for a in result['accounts']:
        lines.append(f"| {labels[a['policy']]} | {'标准' if a['cost']=='standard' else '双倍'} | {a['calendar_cagr']:.2%} | {abs(a['max_drawdown']):.2%} |")
    for a in result['unknown_accounts']:
        lines.append(f"| {labels[a['policy']]} | {a['cost']} | UNKNOWN | UNKNOWN |")
    lines += ['',
        ('本轮形成历史50%/25%候选，仍需单独验证与前瞻观察。' if result['target_historical_candidate_found'] else
         '本轮没有形成50%年化／25%最大回撤候选。保留失败，不调整已冻结的窗口、均值、协方差、约束或成本。'),
        '此窗口已经多次用于研究，不能作为独立样本外验证，也不构成交易资格。', '',
        '## 来源与方法', '',
        '项目0.1.18，HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64。',
        '按项目strategy-dev-manager原生生命周期，扩展原生quantlib.portfolio的配置函数；',
        '这是本地原生扩展，不称为上游盈利策略。没有新股票预测信号，新增Registry定义0、factor_analysis调用0。', '',
        '[PyPortfolioOpt源码](https://github.com/PyPortfolio/PyPortfolioOpt/blob/a6638d2e06dae6f444fd022cfd4b3c528902a85b/pypfopt/efficient_frontier/efficient_frontier.py)',
        '固定提交a6638d2e06dae6f444fd022cfd4b3c528902a85b，声明版本1.6.0，MIT。',
        '七份新源码HTTP200、一次LICENSE.txt404均保留；实际LICENSE从同提交既有收据复用，没有重试404。',
        '15个实际DocReader读取覆盖目标函数、约束、均值、协方差和输出。未导入或执行下载源码。', '',
        '以决策日前253个收盘构造252个简单收益，共同有效日不少于126；已知非普通事件日收益排除，',
        '不填零、不删除入选股票。输入是已有纯拆股／排除现金分红价格指数，属于风险估计代理。',
        '均值采用几何复利年化252，协方差为样本ddof1年化252，rf=0，0≤w≤1，sum(w)=1。',
        '最大夏普最小化其等价凸QP；最小方差只最小化组合方差。均不增加正则、权重上限或换手目标。', '',
        '原生实现用Cholesky变换后的NNLS，并检验KKT误差≤1e-9。',
        '原生要求协方差正定，不修复PSD；所有预期超额收益非正时最大夏普保持UNKNOWN，不回退等权或现金。',
        '来源可以处理半正定协方差，并对输出取整16位；原生保留未取整权重，差异明确保留。', '',
        '独立审计穷举入选最多10只股票的全部非空活跃集合，直接解等式QP；不调用原生NNLS。',
        '24组预检权重最大误差1.943e-16，三个历史截点窗口的独立逐日计算、未来扰动及截断一致。',
        '测试37项通过。保留错误测试路径exit4、初次预检读取404收据缺status导致的失败；',
        '均在六个资金账户之前修正，经济参数未改变。', '',
        '## 原生证据与实际限制', '',
        f"实际尝试{result['native_attempts']}个原生账户，完成{result['actual_successful_native_accounts']}个，SQLite实际initial bench {result['actual_initial_bench_rows']}条。",
        'hypothesis→config→SignalEngine→backtest→link均保留真实回执、状态、工件和SQLite读回；研究克隆全部disabled。',
        '原生账户是唯一主收益证据，独立脚本只做窗口、权重、成交、费用、结算、现金及NAV核对。',
        '两个等权控制与原始34.40%/19.98%标准、32.88%/20.33%压力账户，分别七份资金文件逐字节相同。',
        '实际持仓、可用现金和开盘权益参与后续选择；零权重、整数股和资金可买性会改变未来入选成员。',
        '相同目标预算不意味着实际投入金额相同。', '',
        '标准佣金是成交金额的0.003即30bp，最低USD1；滑点0.001即10bp。压力三项均翻倍。',
        '日历年化按完整起止日365.25天计算，另保留原生252交易日annual_return。',
        '没有新增行情、分红、公司行动或SEC请求；没有订单、部署或服务变更。', '',
        '宏观／新闻研究另有实际结果，组合配置不填补连续新闻历史或发布前一致预期的缺口。',
        '50%/25%总目标继续；本轮只封存两个事先冻结配置方案的结果。', '',
        '证据：[协议](protocol.json)、[结果](results.json)、[运行日志](run_native.log)、',
        '[实际bench](final_bench_readback.json)、[测试](test_receipt.json)、',
        '[预检](preflight_results.json)、[来源读回](native_document_readback.json)。', '']
    (HERE/'README.md').write_text('\n'.join(lines))
    save(HERE/'report_receipt.json', dict(report_sha256=sha(HERE/'README.md'), results_sha256=sha(HERE/'results.json'),
        financial_rules_retuned=False, report_created_after_accounts=True))


if __name__ == '__main__':
    main()
