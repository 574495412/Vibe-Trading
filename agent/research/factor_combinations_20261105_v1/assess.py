"""Post-execution evaluation of the pre-registered family; no fitting or selection updates."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import math
import numpy as np

HERE = Path(__file__).resolve().parent


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def write_new(p, data):
    with Path(p).open('x') as f:
        json.dump(data, f, indent=2, sort_keys=True, allow_nan=False)
        f.write('\n')


def bootstrap(excess, indices):
    # Paired circular moving-block percentile interval. Blocks preserve local
    # serial dependence, not the complete history's changing regime structure.
    draws = excess[indices].mean(axis=1) * 252
    return {
        'annualized_log_excess': float(excess.mean() * 252),
        'one_sided_95pct_lower': float(np.quantile(draws, .05)),
        'six_candidate_bonferroni_95pct_lower': float(np.quantile(draws, .05 / 6)),
        'percentile_95pct_interval': [float(x) for x in np.quantile(draws, [.025, .975])],
        'fraction_bootstrap_positive_descriptive_only': float(np.mean(draws > 0)),
    }


def compare(candidate, control):
    cr = float(candidate['net_nav']['return'])
    br = float(control['net_nav']['return'])
    cdd = float(candidate['net_nav']['max_close_drawdown'])
    bdd = float(control['net_nav']['max_close_drawdown'])
    years = {y: float(v) - float(control['annual_returns'][y])
             for y, v in candidate['annual_returns'].items()}
    recent = float(candidate['continuous_recent_2025_2026_return']) - float(control['continuous_recent_2025_2026_return'])
    checks = {'higher_cumulative_return': cr > br,
              'drawdown_not_larger': cdd <= bdd,
              'positive_recent_excess': recent > 0,
              'at_least_three_positive_calendar_blocks': sum(x > 0 for x in years.values()) >= 3}
    return {'cumulative_return_difference': cr - br,
            'terminal_wealth_relative_return': (1 + cr) / (1 + br) - 1,
            'drawdown_difference': cdd - bdd, 'calendar_return_differences': years,
            'recent_return_difference': recent, 'checks': checks,
            'all_frozen_checks_pass': all(checks.values())}


def main():
    protocol = read(HERE / 'protocol.json')
    execution = read(HERE / 'execution/summary.json')
    verification = read(HERE / 'execution/verification.json')
    if not execution['complete'] or verification['status'] != 'PASS_WITH_DECLARED_LIMITS':
        raise ValueError('Complete accounts and independent verification required')
    accounts = {(s['cost'], s['strategy']): s for s in execution['accounts']}
    curves = {key: read(HERE / 'execution' / ('__'.join(key)) / 'daily_curve.json') for key in accounts}
    dates = [r['date'] for r in next(iter(curves.values()))]
    assert all([r['date'] for r in v] == dates for v in curves.values())
    logreturns = {key: np.diff(np.log([100000.] + [float(r['nav']) for r in rows])) for key, rows in curves.items()}
    n = len(dates)
    rng = np.random.default_rng(20261105)
    starts = rng.integers(0, n, size=(2000, math.ceil(n / 21)))
    indices = ((starts[..., None] + np.arange(21)) % n).reshape(2000, -1)[:, :n]
    results = {}
    for name in protocol['candidates']:
        costs = {}
        for cost in protocol['costs']:
            summary = accounts[cost, name]
            comparisons = {}
            for benchmark in ['spy_buy_hold_full', 'spy_matched_gross', 'quality_only', 'universe_equal_weight']:
                comparisons[benchmark] = compare(summary, accounts[cost, benchmark])
                comparisons[benchmark]['block_bootstrap'] = bootstrap(logreturns[cost, name] - logreturns[cost, benchmark], indices)
            costs[cost] = {'summary': summary, 'comparisons': comparisons}
        results[name] = {'costs': costs,
            'headline_pass_both_costs': all(v['comparisons']['spy_buy_hold_full']['all_frozen_checks_pass'] for v in costs.values()),
            'matched_capital_pass_both_costs': all(v['comparisons']['spy_matched_gross']['all_frozen_checks_pass'] for v in costs.values())}
    protected = read(HERE / 'protected_before.json')['files']
    changed = [p for p, expected in protected.items() if sha(p) != expected]
    if changed:
        raise ValueError('Existing paper configuration changed: ' + str(changed))
    decisions = read(HERE / 'formation/decisions.json')
    overlap = {}
    for name in protocol['candidates']:
        vals = []
        for row in decisions.values():
            a = set(row['allocations'][name]['selected'])
            b = set(row['allocations']['quality_only']['selected'])
            vals.append(len(a & b) / len(a | b) if a | b else 1.)
        overlap[name] = float(np.mean(vals))
    result = {'completed_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'REJECT_ALL_COMBINATIONS_RETAIN_QUALITY_CONTROL',
        'candidates': results, 'selection_overlap_jaccard_vs_quality': overlap,
        'bootstrap_contract': {'method': 'paired circular moving block percentile', 'block_sessions': 21,
            'draws': 2000, 'seed': 20261105, 'annualization_sessions': 252,
            'family_size': 6, 'bonferroni_scope': 'six candidates per fixed cost and benchmark, not joint over all reported controls',
            'meaning': 'descriptive uncertainty on viewed history, not independent OOS or a prospective probability'},
        'original_paper_protection': {'files_verified': len(protected), 'changed': changed},
        'independent_oos_verified': False, 'production_eligible': False, 'orders_enabled': False,
        'inputs': {str(p): sha(p) for p in [HERE/'protocol.json', HERE/'execution/summary.json', HERE/'execution/verification.json', Path(__file__)]}}
    if any(r['headline_pass_both_costs'] or r['matched_capital_pass_both_costs'] for r in results.values()):
        result['status'] = 'REVIEW_REQUIRED_NO_AUTOMATIC_PROMOTION'
    write_new(HERE/'assessment.json', result)
    lines = ['# 固定十股池：多因子组合研究', '',
        '结论：本批六种组合全部未通过事前固定标准。保留失败结果，不调整本批权重、窗口或门槛。', '',
        '2023-01-03开盘至2026-09-30，100,000 USD完整账户；原十股池、共同可用数据、月末形成次日开盘执行。',
        '已有质量因子Q加入动量M、残差动量R、下行风险D、趋势稳定度T，六种固定组合与五个对照在两档成本下执行22个账户。', '',
        '| 策略 | 标准成本累计收益 | 双倍成本累计收益 | 标准成本最大回撤 |', '|---|---:|---:|---:|']
    for name in list(protocol['candidates']) + protocol['controls']:
        a, b = accounts['base', name], accounts['double', name]
        lines.append(f"| {name} | {float(a['net_nav']['return']):.2%} | {float(b['net_nav']['return']):.2%} | {float(a['net_nav']['max_close_drawdown']):.2%} |")
    lines += ['', '所有六个组合在标准成本下均逊于质量单因子、同目标仓位SPY与满仓SPY。因子增加未产生组合优势。',
        '同目标仓位SPY按每月组合目标总仓位再平衡；满仓SPY仅初始买入，二者用途分别是资金占用对照及买入持有机会成本。SPY是可交易代理，不是官方指数。', '',
        '成本：标准手续费30bp/最低1美元、滑点10bp；压力成本均翻倍。整数股、前一日成交量0.1%限制及历史T+2/T+1结算。',
        'EXAS并购款记非可用应收；SPY分红扣30%并记非可用应收，未假定支付或再投资。期末净值含未变现市值，另保存退出费用预留和并购款全额减值敏感性。', '',
        '五因子共2,155个可用标量由独立算法复算，45期全部11类目标持仓核对通过。完整账户重放、现金、费用、结算和贡献复核见 execution/verification.json。',
        '配对21日区块自助法2,000次及六候选Bonferroni下界见 assessment.json。它是已看历史的描述性不确定度，不构成独立样本外证据。',
        '因子相关性、收益贡献、换手、四个年度块、2025年以来连续区间及数据缺失全部保存；不删除差年份或亏损资产。', '',
        '该结论只适用于固定十股池与本账户模型。数据为当前下载版本，并非完整历史版本数据库；并购净款、可交易规则及公司行动覆盖仍有原证据限制。',
        '现有七个模拟账户的18个准入/引擎/策略文件哈希未变；新组合没有晋级，也没有启用真实订单。', '',
        '代码学习来源：[Microsoft Qlib固定版本](https://github.com/microsoft/qlib/blob/a7d5a9b500de5df053e32abf00f6a679546636eb/qlib/contrib/data/loader.py)。本批有符号对数价格R²是注明差异的改编，并非原版Alpha158精确复现。', '',
        '运行：`PYTHONPATH=agent python -m research.factor_combinations_20261105_v1.run`。输出目录采用独占创建，完整复跑应使用新的隔离目录，禁止覆盖本证据包。',
        '研究计划见 PLAN.md；登记见 protocol.json；所有账户经济结果、完整账本及独立检查分别保存在 execution/。', '']
    (HERE/'README.md').write_text('\n'.join(lines))
    included = [p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix not in {'.log', '.pyc'} and p.name != 'completion.json']
    write_new(HERE/'completion.json', {'completed_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': result['status'], 'files': {str(p): sha(p) for p in sorted(included)},
        'orders_enabled': False, 'independent_oos_verified': False})
    print(json.dumps({'status': result['status'], 'accounts': len(accounts), 'protected_files': len(protected)}))


if __name__ == '__main__':
    main()
