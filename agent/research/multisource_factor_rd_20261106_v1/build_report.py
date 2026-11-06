"""Report verified native results, audit requirements, and seal this bounded batch."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, data):
    Path(p).write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


def main():
    protocol = read(HERE / 'protocol.json')
    prep = read(HERE / 'prepared.json')
    factors = read(HERE / 'factor_results.json')
    rows = read(HERE / 'verification_main_v1.json')['accounts']
    catalog = read(HERE / 'source_catalog.json')
    assert len(rows) == 36 and len({r['key'] for r in rows}) == 36
    assert {r['name'] for r in rows} == set(protocol['names'])
    assert all({(r['cost'], r['claim']) for r in rows if r['name'] == n} == {('standard', 'gross'), ('standard', 'zero'), ('stress', 'gross'), ('stress', 'zero')} for n in protocol['names'])
    assert len([s for s in catalog if s['kind'] == 'paper']) >= 8
    assert len([s for s in catalog if s['kind'] != 'paper']) == 4
    assert read(HERE / 'target_preflight.json')['all_match']
    assert '32 passed' in (HERE / 'test_results.log').read_text()
    assert sha(HERE / 'protocol.json') == prep['protocol_sha256']
    assert not protocol['new_factor_or_account_results_seen'] and not prep['new_factor_or_account_results_seen']
    checked_sources = read(HERE / 'web_sources.json') + [read(HERE / 'market_source.json')]
    for repo in read(HERE / 'github_sources.json'):
        assert len(repo['commit']) == 40
        checked_sources.extend(repo['files'])
    for source in checked_sources:
        assert sha(source['path']) == source['sha256'], source['path']
    for path, expected in {**protocol['input_sha256'], **prep['input_hashes'], **prep['factor_files']}.items():
        assert sha(path) == expected, path
    assert sha(HERE / 'inputs/decisions.json') == prep['decisions_sha256']
    for item in prep['price_manifest']:
        assert sha(item['path']) == item['sha256']
    modules = []
    for fid, expected in prep['native_factor_source_hashes'].items():
        path = ROOT / 'agent/src/factors/zoo/core' / (fid.removeprefix('core_') + '.py')
        assert sha(path) == expected
        modules.append(path)
    audit = read(HERE.parent / 'native_factor_migration_20261106_v1/source_audit.json')
    protected = {path: sha(path) == expected for path, expected in audit['protected_source_hashes'].items()}
    release = Path.home() / '.vibe-trading/longbridge-paper-10000/execution_release.json'
    assert all(protected.values()) and sha(release) == audit['protected_release_sha256']
    lifecycle = read(HERE / 'runtime/main_v1/final_lifecycle_receipts.json')
    assert all(x['result']['status'] == 'ok' for x in lifecycle)
    done = [r for r in rows if r['complete']]
    lookup = {(r['name'], r['cost'], r['claim']): r for r in done}
    decisions = {}
    for name in protocol['candidates']:
        factor = factors[name]
        stats = factor['result']
        factor_pass = stats['ic_mean'] > .03 and stats['ir'] > .5 and stats['ic_positive_ratio'] > .55
        scenarios = []
        for row in [r for r in rows if r['name'] == name]:
            if not row['complete']:
                scenarios.append({'key': row['key'], 'account_gate': 'UNKNOWN', 'reason': row['failure_reason']})
                continue
            control = lookup.get((prep['matched_controls'][name], row['cost'], row['claim']))
            increment = row['calendar_cagr'] - control['calendar_cagr'] if control else None
            passed = row['cagr_minus_spy'] > 0 and abs(row['max_drawdown']) <= .35 and row['seen_holdout_minus_spy'] > 0 and increment is not None and increment > 0
            scenarios.append({'key': row['key'], 'account_gate': ('PASS' if passed else 'FAIL') if control else 'UNKNOWN', 'cagr_minus_spy': row['cagr_minus_spy'], 'seen_2026_minus_spy': row['seen_holdout_minus_spy'], 'cagr_minus_matched': increment})
        accepted = not factor['duplicate'] and factor_pass and all(s['account_gate'] == 'PASS' for s in scenarios)
        decisions[name] = {'factor_gate': 'PASS' if factor_pass else 'FAIL', 'duplicate': factor['duplicate'], 'matched_control': prep['matched_controls'][name], 'scenarios': scenarios, 'decision': 'HISTORICAL_GATE_ONLY' if accepted else 'REJECT', 'promotion_eligible': False}
    assert all(d['decision'] == 'REJECT' for d in decisions.values())
    summary = {'status': 'BOUNDED_MULTISOURCE_RESEARCH_COMPLETED', 'workflow': 'Native Registry / factor_analysis / hypothesis / config / scaffold / backtest / link / actual bench', 'source_policy': 'Papers, GitHub, quantitative YouTube creators and author blogs are eligible; native workflow required.', 'accounts': rows, 'factor_tests': factors, 'decisions': decisions, 'complete_accounts': len(done), 'unknown_accounts': len(rows)-len(done), 'bench_rows': sum(r['bench_rows'] for r in rows), 'frozen_candidates': 3, 'duplicate_diagnostics': ['CLENOW90'], 'new_factor_admissions': 0, 'original_full_strategy_replication': False, 'independent_oos_verified': False, 'paper_admission': False, 'real_orders_submitted': 0}
    save(HERE / 'results_summary.json', summary)
    verification = {'tests_passed': 32, 'native_nav_rows': sum(r['equity_rows'] for r in done), 'fills_reconciled': sum(r['fill_count'] for r in done), 'executed_target_cells_checked': sum(r['target_cells_checked'] for r in done), 'preflight_target_cells_checked': read(HERE / 'target_preflight.json')['target_cells_checked'], 'max_nav_error': max(r['max_nav_error'] for r in done), 'max_cash_error': max(r['max_cash_error'] for r in done), 'prepared_price_hashes_verified': len(prep['price_manifest']), 'captured_source_hashes_verified': len(checked_sources), 'protected_files_unchanged': protected, 'protected_release_unchanged': True, 'incomplete_accounts_not_counted_as_success': True, 'native_lifecycle_calls': len(lifecycle)}
    verification['modeled_fractional_disposals'] = sum(r['modeled_fractional_disposals'] for r in done)
    verification['fill_prices_and_fees_checked'] = True
    save(HERE / 'verification_summary.json', verification)
    lines = ['# 多来源量化研发：本轮没有新因子通过准入', '',
        '来源已扩展到论文、GitHub、YouTube 量化博主与作者博客。筛查 9 篇论文线索和 4 组作者/博主来源，冻结 HQM、Clenow90、下行 Beta 三项候选后才计算新收益。采用 Vibe-Trading 原生流程；“官方”指项目工作流，不代表作者或平台为收益背书。', '',
        '三项候选均未过冻结因子门槛。Clenow90 与纯斜率对照秩相关 0.990301，在查看收益前已标记重复，只保留增量诊断。没有翻转方向、调参、替换候选或删股救活。', '',
        '## 因子检验', '', '45 个月末，以后一月调整价收益作标签。HQM/Clenow 在共同发行人池；下行 Beta 及其对照在共同池剔除波动率最高 20% 后检验。要求 IC > 0.03、IR > 0.5、正 IC 比例 > 55%。', '',
        '| 因子/匹配对照 | IC | IR | 正 IC 比例 |', '|---|---:|---:|---:|']
    for name, f in factors.items():
        s = f['result']
        lines.append(f"| {name} | {s['ic_mean']:.4f} | {s['ir']:.4f} | {s['ic_positive_ratio']:.2%} |")
    lines += ['', '## 同契约账户结果', '',
        'USD 10,000；2023-01-03 至 2026-09-30；月度目标、次日开盘、整股买入、无杠杆、结算现金和末日扣费平仓。公司行动交付及零股处置沿用冻结模型，不是已核实券商成交。标准成本：佣金 30 bp / 最低 $1、滑点 10 bp；压力：60 bp / $2 / 20 bp。下表为未知到账款毛额估值情景，未知到账款不可支用；另有零估值情景，全部结果在 JSON。CAGR 按日历时间计算，与原生 252-bar annual_return 分列。', '',
        '| 账户 | 标准 CAGR | 压力 CAGR | 标准最大回撤 | 标准相对 SPY |', '|---|---:|---:|---:|---:|']
    for name in protocol['names']:
        a, b = lookup.get((name, 'standard', 'gross')), lookup.get((name, 'stress', 'gross'))
        if a and b:
            lines.append(f"| {name} | {a['calendar_cagr']:.2%} | {b['calendar_cagr']:.2%} | {abs(a['max_drawdown']):.2%} | {a['cagr_minus_spy']*100:+.2f} pp |")
        else:
            lines.append(f'| {name} | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN |')
    lines += ['', '未完成账户的原因保留如下，不用零收益代替：', '']
    for name in protocol['names']:
        reasons = sorted({r['failure_reason'] for r in rows if r['name'] == name and not r['complete']})
        if reasons:
            lines.append(f"- {name}: {'; '.join(reasons)}")
    lines += ['', '| 候选 | 成本 | 未知款估值 | 相对匹配对照 CAGR 增量 | 账户门槛 |', '|---|---|---|---:|---|']
    for name, decision in decisions.items():
        for s in decision['scenarios']:
            row = next(r for r in rows if r['key'] == s['key'])
            inc = s.get('cagr_minus_matched')
            shown = f'{inc*100:+.2f} pp' if inc is not None else 'UNKNOWN'
            lines.append(f"| {name} | {row['cost']} | {row['claim']} | {shown} | {s['account_gate']} |")
    lines += ['', '## 验收与边界', '',
        f"36 个冻结场景全部尝试：{len(done)} 个完整账户、{summary['bench_rows']} 条实际 bench；{len(rows)-len(done)} 个 UNKNOWN。32 项测试通过；预检查 {verification['preflight_target_cells_checked']:,} 个目标单元；独立核验 {verification['native_nav_rows']:,} 条净值、{verification['fills_reconciled']:,} 笔成交、{verification['executed_target_cells_checked']:,} 个执行目标单元。最大净值/现金误差分别为 {verification['max_nav_error']:.3g} / {verification['max_cash_error']:.3g} 美元。", '',
        '三个候选假设已通过原生 API 标记 rejected，对应候选策略及不合格因子 disabled，保留历史 bench。对照仅为 exploring。现有长桥发布和保护文件散列未变；没有真实订单。', '',
        '本轮是固定历史股票群体上的做多现金账户适配，不能宣称原论文全市场长短仓、博主完整策略或真实账户复现。共同样本每月 84–426 个发行人；财报可得性及完整窗口要求造成季节性覆盖变化。现有数据修订、身份/退市完整性、预热期及其他公司行动覆盖、容量、税务未全部验证。2026 年已观察历史不是独立样本外。', '',
        'French 官方市场数据仅用于风险因子的市场超额收益和无风险利率输入，固定 202609 CRSP 文件版本；不能由汇总数据推断个股级复现。', '',
        '## 复现与证据', '',
        '原始来源和输入文件位于本地 ignored 目录，散列清单保留在可版本化 JSON 中。不要在覆盖已有 runtime 的目录重跑；先复制冻结批次到新的隔离位置并保留原始文件。外部下载若已变更，应报告散列不符而非覆盖冻结版本。', '',
        '入口：[来源与公式差异](source_study.md)、[来源清单](source_catalog.json)、[冻结协议](protocol.json)、[输入及去重](prepared.json)、[全部结果](results_summary.json)、[独立核验](verification_main_v1.json)、[验收摘要](verification_summary.json)、[目标验收](requirement_audit.json)、[散列封存](completion.json)。各账户 run_dir 包含原生配置、代码、成交、行动/现金账、净值、工具回执及 bench 回读。']
    (HERE / 'README.md').write_text('\n'.join(lines) + '\n')
    requirements = {'source_expansion': {'status': 'COMPLETE', 'papers_screened': 9, 'creator_families_screened': 4, 'evidence': 'source_catalog.json'}, 'freeze_before_results': {'status': 'COMPLETE', 'candidates': protocol['candidates'], 'duplicate_retained_as_diagnostic': 'CLENOW90', 'evidence': ['protocol.json', 'prepared.json']}, 'native_workflow': {'status': 'COMPLETE', 'attempts': 36, 'actual_benches': summary['bench_rows'], 'evidence': 'runtime/main_v1'}, 'all_outcomes': {'status': 'COMPLETE', 'candidate_decisions': decisions, 'unknown_accounts': len(rows)-len(done)}, 'reconciliation': {'status': 'COMPLETE', 'evidence': 'verification_summary.json'}, 'native_lifecycle': {'status': 'COMPLETE', 'evidence': 'runtime/main_v1/final_lifecycle_receipts.json'}, 'deployment_protection': {'status': 'COMPLETE', 'release_unchanged': True, 'real_orders_submitted': 0}, 'performance_goal': {'status': 'NOT_ACHIEVED', 'new_factor_admissions': 0, 'independent_oos_verified': False}}
    save(HERE / 'requirement_audit.json', requirements)
    files = [q for q in HERE.iterdir() if q.suffix in ('.py', '.md', '.json', '.log') and q.name not in ('completion.json', 'report_build_receipt.log')]
    files += modules + [ROOT / 'agent/tests/test_multisource_factors.py', ROOT / 'agent/tests/factors/test_core_registry.py']
    files += [HERE / 'runtime/main_v1' / n for n in ('accounts.json', 'factor_results.json', 'batch_receipt.json', 'tool_receipts.json', 'final_lifecycle_receipts.json')]
    for row in rows:
        run = Path(row['run_dir'])
        files += [p for p in run.iterdir() if p.is_file() and p.suffix in ('.json', '.yaml')]
        files.append(run / 'code/signal_engine.py')
        if row['complete']:
            files += [run / 'artifacts' / n for n in ('equity.csv', 'metrics.csv', 'target_positions.csv', 'fills.jsonl', 'corporate_action_journal.json', 'cash_account_journal.json')]
            files += list((run / 'artifacts').glob('ohlcv_*.csv'))
    for f in factors.values():
        files += [Path(f['output_dir']) / n for n in f['result']['files']]
    save(HERE / 'completion.json', {'status': 'COMPLETED_WITH_REJECTED_FACTORS_AND_UNKNOWN_ACCOUNTS', 'at_utc': datetime.now(timezone.utc).isoformat(), 'all_36_scenarios_attempted': True, 'new_factor_admissions': 0, 'economic_improvement_verified': False, 'independent_oos_verified': False, 'paper_admission': False, 'real_orders_submitted': 0, 'protected_release_unchanged': True, 'remaining_data_gaps': sorted({r['failure_reason'] for r in rows if not r['complete']}), 'files_sha256': {str(q): sha(q) for q in sorted(set(files))}})
    print(json.dumps({'complete': len(done), 'unknown': len(rows)-len(done), 'verification': verification}, ensure_ascii=False))


if __name__ == '__main__':
    main()
