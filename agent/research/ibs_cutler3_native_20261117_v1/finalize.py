"""Seal completed native research and negative economic evidence."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
from common import HERE, read, save, sha


def main():
    assert not (HERE / 'evidence_manifest.json').exists()
    result = read(HERE / 'native_results.json')
    verification = read(HERE / 'native_verification.json')
    inputs = read(HERE / 'independent_inputs_audit.json')
    accounts = read(HERE / 'independent_account_audit.json')
    protocol = read(HERE / 'protocol.json')
    assert result['completed_accounts'] == result['actual_initial_benches'] == 6
    assert verification['status'] == 'verified_six_actual_native_accounts_and_benches'
    assert inputs['status'] == 'passed' and inputs['checks_failed'] == 0
    assert accounts['status'] == 'passed' and accounts['accounts_checked'] == 4
    assert not any(r['meets_50_25'] for r in result['accounts'])
    assert sha(HERE / 'independent_inputs_audit.py') == inputs['audit_script_sha256']
    assert sha(HERE / 'independent_account_audit.py') == accounts['code_sha256']
    for row in accounts['audits']:
        assert row['no_policy_request_or_execution_mismatch_detected']
        assert row['native_plans_checked'] == 877
        for name, digest in row['inspected_artifact_sha256'].items():
            assert sha(Path(row['run_dir']) / 'artifacts' / name) == digest
    for group in ['files', 'inputs']:
        for name, digest in read(HERE / 'implementation_freeze.json')[group].items():
            assert sha(name) == digest
    assert sha(HERE / 'run_native.py') == read(HERE / 'execution_freeze.json')['owners'][str(HERE / 'run_native.py')]
    assert sha(HERE / 'references/pagonidis_ibs.pdf') == protocol['expected_paper_sha256']
    assert len(read(HERE / 'native_document_readback.json')) == 27
    assert '17 passed' in (HERE / 'tests_indicator.log').read_text()
    assert '25 passed' in (HERE / 'tests_policy.log').read_text()
    for name, digest in protocol['original14financial_files_exact'].items():
        assert sha(name) == digest
    by_case = {r['key']: r for r in result['accounts']}
    labels = {'baseline': '原股票组合（对照）', 'rsi_only': 'Cutler RSI(3)反转',
              'ibs_filtered': 'IBS＋Cutler RSI(3)反转'}
    lines = ['# IBS／Cutler RSI(3)：六个原生账户完成，新增规则淘汰', '',
             '**结论：在固定的美国股票篮子、次日开盘及原费用合同下，两种新增反转规则均严重亏损；50%年化／25%回撤目标未完成。原组合保留。**', '',
             '账户统一为USD10,000、2023-04-03至2026-09-30、877个NAV交易日、固定495股及原8个执行继承代码、整数股现金、无杠杆、排除现金分红。'
             '标准每边佣金0.3%／最低USD1，滑点0.1%；压力情景全部双倍。表中日历年化直接取实际原生NAV、初始资金与完整日历天数，原生252-bar年化另存，不混用。', '',
             '| 规则 | 标准扣费年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |',
             '|---|---:|---:|---:|---:|']
    for policy, label in labels.items():
        standard, stress = [by_case[policy + '_' + cost] for cost in ['standard', 'stress']]
        lines.append(f"| {label} | {standard['calendar_cagr']:.2%} | {-standard['max_drawdown']:.2%} | {stress['calendar_cagr']:.2%} | {-stress['max_drawdown']:.2%} |")
    lines += ['',
              '原基准两账户各7份财务文件与旧结果逐字节散列相同。本批有6次实际原生hypothesis/config/scaffold/SignalEngine/backtest/link链及6条SQLite初始bench，'
              '其中2个是基准，不能称为6个独立策略。六个hypothesis均关闭为本阶段目标rejected，六个SDM记录disabled；这不否定原基准作为研究参照。', '',
              '来源是Pagonidis《The IBS Effect: Mean Reversion in Equity ETFs》，原PDF426125字节、SHA固定，27页经原生DocReader完整读入。'
              '使用Cutler简单3个价格变化的RSI，低于10进入状态、高于40退出，IBS=(close-low)/(high-low)≤0.5过滤投资状态。'
              '预先固定独立RSI状态解释A；IBS退出不清空RSI状态，可在RSI10–40且IBS重新满足时再进入。原文没有可验证的策略源码，A不称为原文唯一解释。', '',
              '本地适配将单只ETF、同收盘执行改为495只股票篮子、下一实际开盘；新仓用原月度Registry组合优先序，每仓请求最多前收盘NAV的10%，最多10只，实际现金与整数股决定成交。'
              '持仓在来源规则退出前保持原股数。没有事后修改状态解释、阈值、排序、市场、窗口或费用；结果不代表论文ETF原策略收益复现。', '',
              '| 实际成交归因 | 成交笔数 | 平均持仓交易bar | 显式费用USD | 期末实际净损失USD |',
              '|---|---:|---:|---:|---:|']
    for row in accounts['audits']:
        label = labels[row['case'].rsplit('_', 1)[0]] + ('／标准' if row['case'].endswith('_standard') else '／压力')
        lines.append(f"| {label} | {row['native_fills_checked']} | {row['actual_mean_holding_bars']:.2f} | {row['explicit_native_fees']:.2f} | {-row['native_net_pnl']:.2f} |")
    totals = {name: sum(r[name] for r in accounts['audits']) for name in
              ['native_plans_checked', 'native_order_requests_checked', 'native_fills_checked', 'survivor_day_checks']}
    lines += ['',
              '高换手与原费用合同是主要亏损解释，未发现接口错单、幸存持仓日常重配或费用重复计入。'
              '标准RSI账户同一已发生成交在显式费前、已含滑点的实现损益为−26.61美元，IBS为−342.83美元；'
              '费用加回只作实际成交的美元归因，不构成零成本重跑、替代NAV或新的年化收益。', '',
              f"核查：42项实现测试通过；独立输入审计46项检查、{inputs['counts']['six_feature_cells']}个六字段单元精确零差异；"
              '503个桥接CSV特征及42×495原月度优先序精确相同，877个输入时点均为上一完整XNYS收盘。'
              '未来扰动／截断比较各3113550单元，UNKNOWN与缺失优先序按冻结规则保留。'
              f"逐账户审计{totals['native_plans_checked']}次计划、{totals['native_order_requests_checked']}个请求、"
              f"{totals['native_fills_checked']}笔成交和{totals['survivor_day_checks']}个原股数保持日；"
              '全部费用／滑点误差为0，现金／NAV核对最大误差小于USD8e-12。'
              '真实卖出应收款到期和买入可用现金验证T+2／T+1结算锁，没有预用卖款。', '',
              '原生run_card保留unknown-config及模型来源通用警告；不能用配置标签认定结算规则有效。'
              '本批通过实际现金journal、每笔sale receivable到期、每笔buy现金和原生split记录验证实际行为，并与原基准财务散列核对。'
              '本次手写、固定来源的策略实现与完整代码散列已归档；不是训练模型。', '',
              '初次指标测试的一项fixture错误、审计CSV解析的一ULP差异及NumPy整数JSON导出错误均保留；修正仅涉及测试／审计，不改已冻结经济规则或账户结果。'
              '数学等价RSI公式最大差异1.78e-14，阈值分类、状态和投资标志差异均0。', '',
              '本批没有新增Registry定义／FA：这是完整状态策略，沿用已有Registry基准排序。收益只来自实际原生账户，独立审计不构建替代账户。'
              '固定2022股票池、当前版本公开行情、公司事件支持边界和重复观察窗口仍存在，不声称无幸存偏差、历史首次可得或独立样本外通过。'
              '没有新增个股行情、分红／公司行动采集、订单、部署或运行服务变更。', '',
              '[原生结果](native_results.json) · [完整账户／SQLite核验](native_verification.json) · '
              '[独立输入审计](independent_inputs_audit.json) · [逐笔审计](independent_account_audit.json) · '
              '[冻结协议](protocol.json) · [证据清单](evidence_manifest.json)', '',
              f"来源：[论文原始PDF]({protocol['source_paper']})。"]
    (HERE / 'README.md').write_text('\n'.join(lines) + '\n')
    paths = [q for q in HERE.rglob('*') if q.is_file() and '__pycache__' not in q.parts
             and q.name not in ['evidence_manifest.json']
             and not q.name.endswith(('-shm', '-wal'))]
    old_inodes = set()
    for run in protocol['baseline_runs'].values():
        for q in (Path(run) / 'artifacts').glob('ohlcv_*.csv'):
            stat = q.stat()
            old_inodes.add((stat.st_dev, stat.st_ino))
    allocated = {}
    for q in paths:
        stat = q.stat()
        allocated[(stat.st_dev, stat.st_ino)] = stat.st_blocks * 512
    resources = dict(logical_bytes=sum(q.stat().st_size for q in paths),
                     unique_allocated_bytes=sum(allocated.values()),
                     new_allocated_excluding_existing_quote_inodes=sum(n for i, n in allocated.items() if i not in old_inodes),
                     free_bytes=shutil.disk_usage(HERE).free)
    assert resources['logical_bytes'] < protocol['resources']['maximum_logical_study_bytes']
    assert resources['new_allocated_excluding_existing_quote_inodes'] < protocol['resources']['maximum_new_allocated_bytes']
    assert resources['free_bytes'] > protocol['resources']['minimum_free_bytes']
    save(HERE / 'results.json', dict(status='closed_economically_rejected',
         account_results=result, independent_account_totals=totals,
         resources=resources, new_Registry=0, new_FA=0, distinct_unit_tests_passed=42,
         independent_input_checks_passed=46, original_financial_files_exact=14,
         goal_complete=False, independent_OOS=False, orders=0, services_changed=False))
    paths.append(HERE / 'results.json')
    files = {str(q.relative_to(HERE)): sha(q) for q in sorted(paths)}
    save(HERE / 'evidence_manifest.json', dict(sealed_at=datetime.now(timezone.utc).isoformat(),
         files=files, excludes=['__pycache__', 'SQLite transient -wal/-shm'],
         SQLite_authority='strategy_store_closed.sqlite',
         actual_attempts=6, completed_accounts=6, actual_initial_benches=6,
         economic_new_rules=2, unchanged_baseline_cost_controls=2,
         original_financial_files_exact=14, goal_complete=False))
    print('SEALED_NATIVE_IBS_FAILURES', len(files), sha(HERE / 'evidence_manifest.json'), flush=True)


if __name__ == '__main__':
    main()
