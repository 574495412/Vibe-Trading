"""Summarize only independently verified native evidence and seal the batch."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(p):
    return json.loads(p.read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, obj):
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


def main():
    p = read(HERE / 'protocol.json')
    prep = read(HERE / 'prepared.json')
    ver = read(HERE / 'verification_main_v2.json')
    factors = read(HERE / 'factor_results.json')
    rows = ver['accounts']
    assert len(rows) == 24
    assert len({(r['name'], r['cost'], r['claim']) for r in rows}) == 24
    assert read(HERE / 'target_preflight.json')['all_match']
    assert '28 passed' in (HERE / 'test_results.log').read_text()
    assert sha(HERE / 'protocol.json') == prep['protocol_sha256']
    for path, expected in {**p['input_sha256'], **prep['input_hashes'], **prep['factor_files']}.items():
        assert sha(path) == expected, path
    assert sha(HERE / 'inputs/decisions.json') == prep['decisions_sha256']
    for m in prep['price_manifest']:
        assert sha(m['path']) == m['sha256']
    for fid, expected in prep['native_factor_source_hashes'].items():
        assert sha(ROOT / 'agent/src/factors/zoo/core' / (fid.removeprefix('core_') + '.py')) == expected
    audit = read(HERE.parent / 'native_factor_migration_20261106_v1/source_audit.json')
    protected = {path: sha(path) == expected for path, expected in audit['protected_source_hashes'].items()}
    release = Path.home() / '.vibe-trading/longbridge-paper-10000/execution_release.json'
    assert all(protected.values()) and sha(release) == audit['protected_release_sha256']
    complete = [r for r in rows if r['complete']]
    lookup = {(r['name'], r['cost'], r['claim']): r for r in complete}
    decisions = {}
    for name in p['candidates']:
        stats = factors[name]['result']
        factor_pass = stats['ic_mean'] > .03 and stats['ir'] > .5 and stats['ic_positive_ratio'] > .55
        scenarios = []
        for row in [r for r in rows if r['name'] == name]:
            if not row['complete']:
                scenarios.append({'key': row['key'], 'account_gate': 'UNKNOWN', 'reason': row['failure_reason']})
                continue
            economic = row['cagr_minus_spy'] > 0 and abs(row['max_drawdown']) <= .35 and row['seen_holdout_minus_spy'] > 0
            entry = {'key': row['key'], 'account_gate': 'PASS' if economic else 'FAIL', 'cagr_minus_spy': row['cagr_minus_spy'], 'seen_2026_minus_spy': row['seen_holdout_minus_spy']}
            if name == 'FIP_CONT':
                control = lookup.get(('FIP_PRET', row['cost'], row['claim']))
                entry['cagr_minus_pret'] = row['calendar_cagr'] - control['calendar_cagr'] if control else None
                if not control:
                    entry['account_gate'] = 'UNKNOWN'
                elif entry['cagr_minus_pret'] <= 0:
                    entry['account_gate'] = 'FAIL'
            scenarios.append(entry)
        accepted = factor_pass and all(s['account_gate'] == 'PASS' for s in scenarios)
        decisions[name] = {'factor_gate': 'PASS' if factor_pass else 'FAIL', 'scenarios': scenarios, 'decision': 'HISTORICAL_GATE_ONLY' if accepted else 'REJECT', 'promotion_eligible': False}
    summary = {'status': 'BOUNDED_PAPER_RESEARCH_COMPLETED', 'workflow': 'Native Registry / factor_analysis / hypothesis / config / scaffold / backtest / link / bench', 'accounts': rows, 'factor_tests': factors, 'decisions': decisions,
        'complete_accounts': len(complete), 'unknown_accounts': len(rows) - len(complete), 'bench_rows': sum(r['bench_rows'] for r in rows), 'new_candidates': 2,
        'original_paper_replication': False, 'independent_oos_verified': False, 'paper_admission': False, 'real_orders_submitted': 0}
    save(HERE / 'results_summary.json', summary)
    verification = {'tests_passed': 28, 'native_nav_rows': sum(r['equity_rows'] for r in complete), 'fills_reconciled': sum(r['fill_count'] for r in complete), 'executed_target_cells_checked': sum(r['target_cells_checked'] for r in complete),
        'preflight_target_cells_checked': read(HERE / 'target_preflight.json')['target_cells_checked'], 'max_nav_error': max(r['max_nav_error'] for r in complete), 'max_cash_error': max(r['max_cash_error'] for r in complete),
        'prepared_price_hashes_verified': len(prep['price_manifest']), 'protected_files_unchanged': protected, 'protected_release_unchanged': True,
        'incomplete_accounts_not_counted_as_success': True, 'main_v1_superseded': True}
    save(HERE / 'verification_summary.json', verification)
    lines = ['# 论文因子原生研发：两项候选均未通过', '',
        '已按项目官方工作流完成论文读取、公式提取、Registry 实现、原生因子分析、假设/配置/SignalEngine/回测/bench 记录。新增公式与账户适配为明确标注的本地扩展。两项候选按冻结门槛淘汰；本轮没有验证出能提高收益的新因子。', '',
        '论文来源：[Bali 等（2011）MAX](https://pages.stern.nyu.edu/~rwhitela/papers/max%20jfe11.pdf)、[Da 等（2014）FIP](https://academicweb.nd.edu/~zda/Frog.pdf)。详细公式、原论文与本地适配差异见 [source_study.md](source_study.md)。52 周高点、毛利率已研究过，本轮不重复算作新候选。', '',
        '## 原生因子检验', '',
        '45 个月末，下一月调整收盘价毛收益标签。MAX 在共同样本检验；FIP 仅在 PRET 动量赢家组检验；PRET 是匹配对照。预设要求 IC > 0.03、IR > 0.5、正 IC 比例 > 55%。', '',
        '| 因子 | 平均 IC | IR | 正 IC 比例 | 结论 |', '|---|---:|---:|---:|---|']
    for name, f in factors.items():
        s = f['result']
        lines.append(f"| {name} | {s['ic_mean']:.4f} | {s['ir']:.4f} | {s['ic_positive_ratio']:.2%} | 未过门槛 |")
    lines += ['', 'MAX 方向与论文假设在本地样本中相反；FIP 条件 IC 接近零且分组不单调。保留失败方向，不翻转符号、调整窗口或组合救活。该结论针对本地适配样本，不是否定论文原始全市场长短仓结果。', '',
        '## 同契约原生账户', '',
        'USD 10,000；2023-01-03 至 2026-09-30；整股、无杠杆、结算现金、公司行动、末日扣费平仓。标准成本为佣金 30 bp / 最低 $1，滑点 10 bp；压力为 60 bp / $2 / 20 bp。CAGR 按实际日历时间计算，原生 252-bar annual_return 另列 JSON。下表为毛额应收款情景；未知到账资金不能用于买入，零估值情景也全部保留。', '',
        '| 账户 | 标准 CAGR | 压力 CAGR | 标准最大回撤 | 标准相对 SPY |', '|---|---:|---:|---:|---:|']
    unknown_notes = []
    for name in p['names']:
        a, b = lookup.get((name, 'standard', 'gross')), lookup.get((name, 'stress', 'gross'))
        if a and b:
            lines.append(f"| {name} | {a['calendar_cagr']:.2%} | {b['calendar_cagr']:.2%} | {abs(a['max_drawdown']):.2%} | {a['cagr_minus_spy'] * 100:+.2f} pp |")
        else:
            reasons = sorted({r.get('failure_reason', 'inspect native receipt') for r in rows if r['name'] == name and not r['complete']})
            lines.append(f"| {name} | 未知 | 未知 | 未知 | 未知 |")
            unknown_notes.append(f"{name}：{'；'.join(reasons)}。未删股或填零以补全收益。")
    for note in unknown_notes:
        lines += ['', note]
    lines += ['', 'FIP 相对纯动量对照的增量，逐情景记录如下：', '', '| 成本 | 未知款估值 | FIP − PRET CAGR |', '|---|---|---:|']
    for s in decisions['FIP_CONT']['scenarios']:
        if 'cagr_minus_pret' in s and s['cagr_minus_pret'] is not None:
            row = next(r for r in rows if r['key'] == s['key'])
            lines.append(f"| {row['cost']} | {row['claim']} | {s['cagr_minus_pret'] * 100:+.2f} pp |")
    lines += ['', '## 工程修复与验收', '',
        '独立目标检查发现 v1 SignalEngine 在报价结束后仍前填可选标记，使已结束序列污染其他股票的赢家组规模和排名。已修复为缺少当前报价即不可选；论文公式、冻结样本、成本、持仓数和门槛均未改。旧批次记录和 bench 保留并全部标记失效，以 main_v2 为主证据。', '',
        f"最终 24 个场景：{len(complete)} 个完整原生账户 / {sum(r['bench_rows'] for r in rows)} 条实际 bench，{len(rows)-len(complete)} 个因未解决行动保持 UNKNOWN。28 项测试通过；预检查 86,220 个目标单元。已完成账户独立核验 {verification['native_nav_rows']:,} 条净值、{verification['fills_reconciled']:,} 笔成交及 {verification['executed_target_cells_checked']:,} 个执行目标单元；最大净值误差 {verification['max_nav_error']:.3g} 美元。", '',
        '研究库中的两项候选假设已 rejected、对应策略及未达标因子已 disabled，历史 bench 保留。未完成的对照仍为 unknown。现有长桥发布及保护文件散列一致，本轮未提交真实订单。', '',
        '## 证据边界', '',
        '这是固定历史群体、月度做多现金账户适配；不是 CRSP/Compustat 全市场原样复现，也未验证独立样本外。共同样本每月 84–426 家，FIP 先限制动量前五分之一，缺额留现金。公司行动与缺失标签、数据修订、费用、小账户整股约束、税务、容量均可能影响结论。通过原生工作流保证的是流程可核验，不保证超额收益。', '',
        '证据入口：[冻结协议](protocol.json)、[准备及去重散列](prepared.json)、[逐账户结果](results_summary.json)、[独立核验](verification_main_v2.json)、[核验摘要](verification_summary.json)、[修复记录](correction_record.json)。JSON 中的 run_dir 指向实际原生配置、日志、成交、行动/现金账、日净值、工具回执和 bench 回读。']
    (HERE / 'README.md').write_text('\n'.join(lines) + '\n')
    files = [q for q in HERE.iterdir() if q.suffix in ('.py', '.md', '.json', '.log') and q.name not in ('completion.json', 'report_build_receipt.log')]
    files += [ROOT / 'agent/src/factors/zoo/core' / (fid.removeprefix('core_') + '.py') for fid in ('core_equity_max_month', 'core_equity_fip_id', 'core_equity_fip_pret')]
    files += [ROOT / 'agent/tests/test_paper_equity_factors.py', ROOT / 'agent/tests/factors/test_core_registry.py']
    for batch in ('main_v1', 'main_v2'):
        files += [HERE / 'runtime' / batch / n for n in ('accounts.json', 'factor_results.json', 'final_lifecycle_receipts.json')]
    files += [HERE / 'runtime/main_v2/batch_receipt.json']
    save(HERE / 'completion.json', {'status': 'COMPLETED_WITH_REJECTED_FACTORS_AND_UNKNOWN_ACTION_ACCOUNTS', 'at_utc': datetime.now(timezone.utc).isoformat(),
        'all_24_main_scenarios_attempted': True, 'native_completed_accounts': len(complete), 'native_unknown_accounts': len(rows) - len(complete), 'new_factor_admissions': 0,
        'economic_improvement_verified': False, 'independent_oos_verified': False, 'paper_admission': False, 'real_orders_submitted': 0, 'protected_release_unchanged': True,
        'remaining_data_gaps': sorted({r['failure_reason'] for r in rows if not r['complete']}), 'files_sha256': {str(q): sha(q) for q in files}})
    print(json.dumps({'complete': len(complete), 'unknown': len(rows) - len(complete), 'decisions': decisions, 'verification': verification}, ensure_ascii=False))


if __name__ == '__main__':
    main()
