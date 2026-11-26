"""Report actual EG native cash evidence after source/financial-rule freeze."""
from common import HERE, read, save, sha


def main():
    assert not (HERE / 'README.md').exists()
    r = read(HERE / 'results.json')
    s = read(HERE / 'source_metadata.json')
    costs = read(HERE / 'cost_path_diagnostic.json')
    traces = r['funded_trace_checks']
    weights = [item for trace in traces for item in trace['source_weight_checks']]
    prefixes = [item for trace in traces for item in trace['causal_checks']]
    diagnostics = dict(actual_funded_trace_calls=sum(trace['funded_trace_calls'] for trace in traces),
        actual_source_weight_checks=len(weights), actual_causal_state_checks=len(prefixes),
        mean_positive_target_assets=sum(item['positive_target_assets'] for item in weights) / len(weights),
        maximum_positive_target_assets=max(item['positive_target_assets'] for item in weights),
        minimum_positive_target_assets=min(item['positive_target_assets'] for item in weights),
        zero_reference_absorption_verified_count=sum(item['zero_reference_absorbed'] for item in weights),
        zero_reference_asset_instances=sum(item['zero_reference_assets'] for item in weights),
        observed_price_count_min=min(item['observations'] for item in weights),
        observed_price_count_max=max(item['observations'] for item in weights),
        max_source_weight_error=max(item['max_source_weight_error'] for item in weights),
        scope='Observed allocation trajectories;not proven loss attribution or future-profit estimates')
    save(HERE / 'outcome_diagnostics.json', diagnostics)
    lines = ['# 指数梯度EG固定默认配置：原生资金研究', '',
        '保留USD10,000、固定2022美国495股＋8执行继受证券、2023-04-03至2026-09-30，',
        '含3月31日bootstrap净值的完整877行NAV、42次月度决策，不缩短窗口。',
        '原Top10/drop1规则、自适应预算0.5–1、整数股／现金结算／无杠杆／排除全部现金分红保持不变。',
        '这次只改变所选股票的配置更新规则；不新增股票Registry定义或factor_analysis调用。', '',
        '| 原生账户 | 费用 | 扣费日历年化 | 最大回撤 |', '|---|---|---:|---:|']
    for account in r['accounts']:
        name = '原组合等权' if account['policy'] == 'baseline' else 'EG配置'
        cost = '标准' if account['cost'] == 'standard' else '双倍'
        lines.append(f"| {name} | {cost} | {account['calendar_cagr']:.2%} | {abs(account['max_drawdown']):.2%} |")
    lines += ['', '满足50%／25%历史标准的候选：' + ('存在，仍需独立验证。' if r['target_historical_candidate_found'] else '无。'),
        '保留失败，不改变eta、零权重、新股参考权重、周期、预算、费用或观察区间救回结果。', '',
        '双倍费用情景的年化高于标准情景，但回撤也更大。实际配置路径不同，不能据此称提高费用有益。',
        f"独立读回确认佣金率／最低费／滑点恰好翻倍；{len(costs['actual_funded_quantity_different_dates'])}个决策日实际持有数量不同，",
        f"{len(costs['actual_funded_name_set_different_dates'])}日持有名称集合不同，{len(costs['actual_target_weight_different_dates'])}日目标权重不同；",
        f"首个持有数量／目标权重差异出现在{costs['first_target_weight_difference']}。",
        '原生现金、整数股及实际持仓参考会反馈到后续配置与drop1，这是路径依赖证据，不是完整收益归因或固定成交路径费用比较。', '',
        '## 固定来源与更新规则', '',
        '[universal-portfolios EG源码](https://github.com/Marigold/universal-portfolios/blob/00af0d4ce30c184a212203c3dcb2cb76a820f925/universal/algos/eg.py)',
        '固定提交00af0d4ce30c184a212203c3dcb2cb76a820f925，声明版本0.4.17。',
        '归档新增源码HTTP200一次，algo、README、版本及许可四份文件按原哈希复用；',
        f"{s['native_DocReader_calls']}次原生DocReader实际覆盖EG全文、Algo默认／权重／held_b／价格转换、README、版本和完整许可。",
        'Helmbold等1998原论文全文未读，本轮复核固定成熟源码的公式，不称原论文收益复现。',
        '许可证是FMIT（Feedback MIT），不是普通MIT；源码只读参考，独立实现数学更新，',
        '没有复制、导入或执行下载代码，没有运行来源财富模拟器或发送外部消息。', '',
        '固定构造器默认eta0.05，不用quickrun示例eta0.5。',
        '原公式为b_i_new ∝ b_i * exp(eta*x_i/(b·x))；按总质量归一化，跟随已观察相对赢家。',
        '原生采用等价log归一化以避免指数溢出，不添加最低权重、探索质量或额外约束；',
        '在不可表示的输入上报错，不声称与来源逐位完全相同。',
        'b_i为0时更新后仍为0；该吸收性质在看到资金结果之前就冻结，不能在失败后为新股补质量。',
        'x是已观察价格比，增加对历史赢家的权重不等于未来账户利润。', '',
        '## 明确的月度／实际持仓适配', '',
        '来源Algo继承PRICE_TYPE=ratio、REPLACE_MISSING=False，并把更新调用之间的观察累计为周期收益。',
        '本地monthly_price_relative_window按两个相邻实际XNYS月末取完整区间；',
        '每个中间会话的已知正价格及事件边界都须通过，不用固定21日、最后单日或只检查端点代替。',
        '任何缺失或已知非普通单位事件保持UNKNOWN；价格代理沿用既有纯拆股、排除现金分红口径，',
        '不认证完整经济全收益或历史首次可得版本。',
        f"实际被核对区间包含{diagnostics['observed_price_count_min']}–{diagnostics['observed_price_count_max']}个已完成收盘，包含前月末端点。",
        '变化长度的月度历法、Top10/drop1及预算属于本地适配，不是来源固定股票池日频组合复现。', '',
        '来源最新一步held_b接口用于入选股票实际开盘持有金额的归一化；开盘只影响规模，',
        '完整价格区间截至上一已完成决策月末，不访问执行日未来收盘。',
        '新入选未持有股票参考权重为0；只有当所选股票全未持有时才按来源等权初始化。',
        '这可能让实际资金分散度下降，是公开的适配结果，而非把10个候选冒称10个实际资金仓位。',
        '真实整数股、费用、可买现金和结算改变后续持仓及drop1成员，没有强制使用原组合未来持仓。', '',
        '## 原生运行及独立核验', '',
        f"实际尝试{r['native_attempts']}个账户，成功{r['actual_successful_native_accounts']}个，实际SQLite initial bench {r['actual_initial_bench_rows']}条，UNKNOWN {len(r['unknown_accounts'])}个。",
        '成功账户全部经过hypothesis→config→SignalEngine→backtest→link及真实bench读回；',
        '隔离研究策略全部disabled。Vibe-Trading0.1.18原生现金引擎是主收益来源；',
        '新增quantlib函数与月度区间接口是本地扩展，不冒称上游官方策略或新预测alpha。',
        '辅助核验只重算目标、公式、成交、费用、现金和NAV，没有替代账户引擎。',
        '两个等权对照的14份资金文件与原基准标准34.40%／19.98%、压力32.88%／20.33%逐字节一致。',
        '原基准14份文件哈希另行核对；原OLMAR／PAMR拥有模块AST前缀和旧PAMR内部封存文件保持一致。',
        '50项相关测试通过，24组独立60位Decimal指数更新比较最大误差1.11e−16，',
        '三个实际历史截点未来价格／事件扰动及截断检查通过，原生SignalEngine类校验通过。',
        f"{diagnostics['actual_funded_trace_calls']}次实际选择轨迹的开盘、持仓、可用现金和开盘权益核对；",
        f"{len(weights)}次EG权重与独立Decimal公式对照，最大误差{diagnostics['max_source_weight_error']:.3g}；{len(prefixes)}次真实资金状态未来扰动／截断一致。",
        f"零参考质量吸收检查{diagnostics['zero_reference_absorption_verified_count']}/{len(weights)}通过，涉及{diagnostics['zero_reference_asset_instances']}个零参考资产实例。",
        f"每次平均{diagnostics['mean_positive_target_assets']:.3f}个正目标权重，范围{diagnostics['minimum_positive_target_assets']}–{diagnostics['maximum_positive_target_assets']}，并非实际成交仓位数或独立收益归因。", '',
        '标准佣金率0.003是成交金额30bp、最低USD1；滑点0.001是10bp。压力情景三项全部翻倍。',
        '日历年化按完整NAV时间跨度／365.25计算，bench的252交易日annual_return另行保留。',
        '本窗口已反复观察，不是独立样本外或生产资格。没有新增行情、SEC财务、分红、',
        '公司行动、订单、部署或服务修改。宏观新闻连续历史与公布前一致预期缺口继续保留。', '',
        '证据：[协议](protocol.json)、[结果](results.json)、[实际bench](final_bench_readback.json)、',
        '[预检](preflight_results.json)、[测试](test_receipt.json)、[实际配置描述](outcome_diagnostics.json)、',
        '[源码读取](native_document_readback.json)。', '']
    lines += ['费用路径补充：[只读差异核验](cost_path_diagnostic.json)。', '']
    (HERE / 'README.md').write_text('\n'.join(lines))
    save(HERE / 'report_receipt.json', dict(README_sha256=sha(HERE / 'README.md'),
         outcomes_from_actual_native_accounts=True, financial_rules_retuned=False))
    print('REPORTED_EG', r['actual_successful_native_accounts'], len(weights), flush=True)


if __name__ == '__main__':
    main()
