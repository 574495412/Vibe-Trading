"""Report completed native funds and source limits after immutable rule freeze."""
from common import HERE, read, save, sha


def main():
    assert not (HERE / 'README.md').exists()
    r = read(HERE / 'results.json')
    s = read(HERE / 'source_metadata.json')
    traces = r['funded_trace_checks']
    weights = [item for trace in traces for item in trace['source_weight_checks']]
    prefixes = [item for trace in traces for item in trace['causal_checks']]
    diagnostics = dict(actual_funded_trace_calls=sum(trace['funded_trace_calls'] for trace in traces),
        actual_source_weight_checks=len(weights), actual_causal_state_checks=len(prefixes),
        mean_positive_target_assets=sum(item['positive_target_assets'] for item in weights) / len(weights),
        maximum_positive_target_assets=max(item['positive_target_assets'] for item in weights),
        epsilon_constraint_after_projection_met_count=sum(item['epsilon_constraint_met'] for item in weights),
        max_source_weight_error=max(item['max_source_weight_error'] for item in weights),
        scope='Observed allocation trajectories,not causal loss attribution or future-profit estimates')
    save(HERE / 'outcome_diagnostics.json', diagnostics)
    lines = ['# PAMR固定默认配置：原生资金研究', '',
        '沿用固定2022美国495股＋8个执行继受证券、USD10,000、2023-04-03至2026-09-30，',
        '保留3月31日bootstrap净值、完整877行NAV和42次月度决策，不缩短窗口。',
        '原Top10/drop1选股、自适应预算0.5–1、整数股、现金结算、无杠杆、排除全部现金分红保持不变。',
        '本轮只改变入选股票的配置更新规则，不新增股票Registry因子或factor_analysis。', '',
        '| 原生账户 | 成本 | 扣费日历年化 | 最大回撤 |', '|---|---|---:|---:|']
    for account in r['accounts']:
        label = '原组合等权' if account['policy'] == 'baseline' else 'PAMR配置'
        cost = '标准' if account['cost'] == 'standard' else '双倍'
        lines.append(f"| {label} | {cost} | {account['calendar_cagr']:.2%} | {abs(account['max_drawdown']):.2%} |")
    if r['target_historical_candidate_found']:
        lines += ['', '本批存在满足50%／25%的历史研究候选，尚须独立验证；不冒充实盘或生产资格。']
    else:
        lines += ['', '本批未形成50%年化／25%最大回撤候选。保留失败，不调整epsilon、variant、步长上限、',
                  '输入窗口、参考权重、预算、选股、费用或观察区间救回结果。']
    lines += ['',
        '## 固定源码与本地适配', '',
        '[universal-portfolios PAMR源码](https://github.com/Marigold/universal-portfolios/blob/00af0d4ce30c184a212203c3dcb2cb76a820f925/universal/algos/pamr.py)',
        '固定提交00af0d4ce30c184a212203c3dcb2cb76a820f925，声明版本0.4.17。',
        '本轮归档新增源码HTTP200一次，五份支持源码／许可按既有哈希复用；',
        f"{s['native_DocReader_calls']}次原生DocReader实际覆盖PAMR全文、simplex、权重更新／held_b／价格转换、README、版本及完整许可。",
        '原始PAMR论文全文未读，本研究忠实于固定成熟代码的数学更新，不能称原论文收益复现。',
        '许可证是FMIT（Feedback MIT），不是普通MIT。源码只读参考，本地公式独立实现，',
        '没有复制或导入执行下载代码，没有运行其财富模拟器或发送外部消息。', '',
        '固定默认variant0、epsilon0.5；C500在variant0中不参与更新，不测试variant1/2。',
        'x为两个已完成收盘之比，loss=max(0,b·x−epsilon)，',
        'lambda=min(100000,loss/||x−mean(x)||²)，再将b−lambda(x−mean(x))投影到非负单位单纯形。',
        '100000上限来自成熟源码，不是本地寻优；投影后不保证b·x≤epsilon。',
        '这里的x是已观察价格比，不是未来收益预测，epsilon0.5也不是资金回报承诺。',
        '等价格比下源码先产生inf/nan再取上限，本地显式处理零方差，更新方向为0并保留参考权重，',
        '避免警告但不声称逐位相同的数值执行。', '',
        '来源Algo._step_through支持最新一步held_b实际权重覆盖；本地按原生执行时点',
        '已知开盘价计算入选实际持有金额并归一化。新入选未持有股票参考权重为0，',
        '仅当所选股票全未持有时，采用来源等权初始化。现金由原预算和原生账户处理。',
        '开盘状态只用于配置规模，价格比只看上一已完成决策日及其前一会话收盘。',
        '原生price_relative_window复用已哈希及日历准入的history，要求两个真实价格均有限正值、',
        '对应窗口无已知非普通单位事件，不采用来源REPLACE_MISSING。',
        '沿用原纯拆股／排除现金分红价格代理，不认证完整公司行动经济收益或历史首次可得。', '',
        '固定股票池日频来源与本地月度Top10/drop1、变化的入选成员、开盘实际权重和外部预算不同，',
        '本轮是明确的本地适配，不是来源完整固定池日频组合复现。',
        '实际整数股、可用现金和结算会改变持仓与未来drop1成员，没有强制使用基准的未来持仓。',
        'PAMR与已有OLMAR同属均值回归配置家族；新增算法不自动构成独立经济机制。', '',
        '## 实际原生运行与核验', '',
        f"实际尝试{r['native_attempts']}个账户，成功{r['actual_successful_native_accounts']}个，实际SQLite initial bench {r['actual_initial_bench_rows']}条；UNKNOWN {len(r['unknown_accounts'])}个。",
        '每个成功账户均沿hypothesis→config→SignalEngine→backtest→link执行，',
        '成功状态、工具回执、原生工件、记录状态及实际SQLite bench逐一核对；研究策略全部disabled。',
        '项目0.1.18原生现金引擎是主收益来源。quantlib.online_allocation的PAMR新增函数与',
        'online_allocation_inputs的新输入接口为本地扩展，不称上游官方盈利功能。',
        '辅助脚本只重算公式、目标、成交、费用、现金及NAV，不产生替代账户。', '',
        '两个等权对照的14份资金文件与原始34.40%／19.98%、压力32.88%／20.33%账户逐字节一致；',
        '原基准14份文件哈希也单独保持一致。原OLMAR数学与输入模块AST前缀完全一致，',
        '其旧源码、结果和封存文件保留；没有改写前一轮OLMAR失败。',
        '33项相关测试通过。预检24组独立标量／二分投影权重最大误差3.33e−15，',
        '三个真实历史截点未来扰动／截断检查通过，原生SignalEngine类校验通过。',
        '首轮预检因归档glob同时匹配测试模块而退出；错误日志与版本保留，',
        '精确匹配归档文件名后重新完成，发生在实际账户前，没有金融参数或规则修改。', '',
        f"{diagnostics['actual_funded_trace_calls']}次实际选择轨迹核对开盘、持仓、可用现金及开盘权益；",
        f"{len(weights)}次PAMR权重与独立投影对照，最大误差{diagnostics['max_source_weight_error']:.3g}；{len(prefixes)}次真实资金状态未来扰动／截断一致。",
        f"每次平均{diagnostics['mean_positive_target_assets']:.3f}个正目标权重，最多{diagnostics['maximum_positive_target_assets']}个（10个候选）；",
        f"投影后满足epsilon约束{diagnostics['epsilon_constraint_after_projection_met_count']}/{len(weights)}次。",
        '这些是已观察配置轨迹描述，不能直接认证亏损归因、未来收益或实际成交持股数。', '',
        '标准佣金率0.003是成交金额30bp，最低USD1；滑点0.001是10bp，压力三项全部翻倍。',
        '日历年化按完整原生NAV起止跨度和365.25计算，另保留bench的252交易日annual_return，不能混用。',
        '本窗口已经反复观察，不是独立样本外或实盘资格。没有新增行情、SEC财务、分红、公司行动采集、',
        '订单、部署或运行服务变更。宏观新闻连续历史和公布前一致预期缺口继续保留。', '',
        '证据：[协议](protocol.json)、[结果](results.json)、[实际bench](final_bench_readback.json)、',
        '[预检](preflight_results.json)、[测试](test_receipt.json)、[实际配置描述](outcome_diagnostics.json)、',
        '[源码读取](native_document_readback.json)、[预检技术修复](technical_preflight_fix_receipt.json)。', '']
    (HERE / 'README.md').write_text('\n'.join(lines))
    save(HERE / 'report_receipt.json', dict(README_sha256=sha(HERE / 'README.md'),
         outcomes_from_actual_native_accounts=True, financial_rules_retuned=False))
    print('REPORTED_PAMR', r['actual_successful_native_accounts'], len(weights), flush=True)


if __name__ == '__main__':
    main()
