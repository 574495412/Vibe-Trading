"""Seal historical validation and initial forward admission, excluding live files."""
from pathlib import Path
import shutil
import subprocess

from .forward import HERE, RUNTIME, runtime_plan, account_status
from .forward_sources import read, sha, now
from .register import SOURCE
from ..cross_market_promotion_20261104.paper_store import immutable_json


def main():
    if (HERE / 'completion.json').exists():
        raise ValueError('Completion is immutable')
    original = read(SOURCE / 'completion.json')
    assert sha(SOURCE / 'completion.json') == 'bf8cb7af51e25f58a3b180227111bc6bc50c3c2e2338109623c6121747d749a1'
    assert all(sha(p) == h for p, h in original['files'].items())
    protocol = read(HERE / 'protocol.json')
    assert all(sha(p) == h for p, h in protocol['sources'].items())
    plan, release = runtime_plan()
    protected = read(HERE / 'protected_before.json')['files']
    assert len(protected) == 18 and all(sha(p) == h for p, h in protected.items())
    native = read(HERE / 'native_execution/summary.json')
    assert native['status'] == 'PASS_ALL_NATIVE_ETF_PARITY' and len(native['accounts']) == 10 and not native['failures']
    assert all(row['audit']['status'] == 'PASS_NATIVE_LEDGER_VS_FROZEN_ETF_ACCOUNT' for row in native['accounts'])
    assert '4 passed' in (HERE / 'native_tests.log').read_text()
    assert '8 passed' in (HERE / 'forward_tests_final.log').read_text()
    probe = read(HERE / 'source_transport_probe_v2/summary.json')
    assert probe['transport_and_parser_status'] == 'PASS_8_CURRENT_SOURCES'
    assert sha(HERE / 'source_transport_probe_v2/QQQ_issuer.json') == sha(SOURCE / 'capture_extra/QQQ_distributions.json')
    activation = read(HERE / 'paper_reactivation_v2.json')
    command = subprocess.check_output(['ps', '-p', str(activation['pid']), '-o', 'pid=,command='], text=True).strip()
    assert str(HERE / 'paper_supervisor.json') in command
    supervisor = read(RUNTIME / 'supervisor/state.json')
    assert supervisor['pid'] == activation['pid'] and supervisor['process_state'] == 'running'
    assert supervisor['jobs']['etf_forward_daily']['success'] is True and supervisor['orders_enabled'] is False
    assert supervisor['config_sha256'] == sha(HERE / 'paper_supervisor.json')
    status = read(RUNTIME / 'status.json')
    assert status['implementation_release_sha256'] == release and status['new_model_fills'] == 0
    snapshots = {name: account_status(RUNTIME / 'accounts' / name) for name in plan['accounts']}
    assert all(s['equity'] == '100000' and s['fill_count'] == 0 and s['observed_return'] == '0' for s in snapshots.values())
    assert all(not any(int(q) for q in s['positions'].values()) for s in snapshots.values())
    initial = {'checked_at_utc': now(), 'matching_process_command': command,
               'supervisor': supervisor, 'status': status, 'accounts': snapshots,
               'implementation_release_sha256': release, 'orders_enabled': False,
               'old_protected_files_verified': protected}
    immutable_json(HERE / 'initial_runtime_verification.json', initial)
    policy_hashes = {str(RUNTIME / 'accounts' / name / 'policy.json'): sha(RUNTIME / 'accounts' / name / 'policy.json') for name in plan['accounts']}
    admission = {'admitted_at_utc': plan['registered_at_utc'], 'checked_at_utc': now(),
                 'status': 'ADMITTED_INDEPENDENT_MODEL_PAPER', 'candidate': 'quality_momentum',
                 'weights': {'QUAL': '.5', 'MTUM': '.5'}, 'user_mandate_confirmed': True,
                 'historical_return_drawdown_and_holdout_gates_passed_both_costs': True,
                 'native_execution_accounts_verified': 10,
                 'native_daily_states_verified': sum(r['audit']['daily_states_verified'] for r in native['accounts']),
                 'native_model_fills_verified': sum(r['audit']['fills_verified'] for r in native['accounts']),
                 'native_order_requests_verified': sum(r['audit']['requested_orders_verified'] for r in native['accounts']),
                 'tests_passed': 12, 'new_hypotheses': 0,
                 'new_paper_candidate_accounts': 1, 'new_paper_control_accounts': 4,
                 'initial_forward_fills': 0, 'initial_forward_profit': '0',
                 'first_decision_session': plan['first_decision_session'], 'first_execution_session': plan['first_execution_session'],
                 'post_split_completed_prices_verified': False, 'initial_state': status['state'],
                 'old_balanced_failure_preserved': True, 'statistical_alpha_proven': False,
                 'better_than_every_component': False, 'best_available_strategy_proven': False,
                 'historical_holdout_is_new_unseen_OOS': False,
                 'broker_authenticated': False, 'production_eligible': False, 'orders_enabled': False,
                 'paper_protocol_sha256': sha(HERE / 'paper_protocol.json'),
                 'native_summary_sha256': sha(HERE / 'native_execution/summary.json'),
                 'new_account_policy_hashes': policy_hashes}
    immutable_json(HERE / 'admission.json', admission)
    summaries = {r['account']: r['summary'] for r in native['accounts']}
    lines = [
        '# 收益优先标准复核与独立模拟观察', '',
        '按用户最新明确选择“收益优先：争取跑赢标普，历史最大回撤控制在35%以内”，质量ETF QUAL与动量ETF MTUM各50%的月度组合通过含成本历史留出段及原生执行验证，已进入独立的本地模型模拟观察。新账户初始收益为0，尚无前瞻成交，更不是实盘收益。', '',
        '这是对既有结果的明确、事后标准复核。四个ETF候选的定义、权重、原窗口、成本均未修改；原均衡标准及统计检验失败记录完整保留。没有将已看过的历史分段改称新的独立样本外。', '',
        '## 同口径历史结果', '',
        '2015-01-02至2026-09-30；每账户独立100,000美元，现金股票账户、不加杠杆。正常费用为成交额30bp（最低1美元）及10bp滑点，股息按固定30%扣减模型处理。均使用同样的整数股、前日成交量上限、历史现金结算与月度分红现金投入规则。', '',
        '| 正常成本账户 | 累计收益 | 年化收益 | 最大日收盘回撤 | 2023–2026年9月历史留出段 |',
        '|---|---:|---:|---:|---:|']
    names = [('quality_momentum', '质量＋动量各50%'), ('SPY_monthly', 'SPY月度再投'),
             ('MTUM_monthly', '纯动量MTUM'), ('QUAL_monthly', '纯质量QUAL'), ('QQQ_monthly', 'QQQ月度再投')]
    for key, label in names:
        s = summaries['base__' + key]
        lines.append(f"| {label} | {100*s['return']:.2f}% | {100*s['cagr']:.2f}% | {100*s['max_close_drawdown']:.2f}% | {100*s['block_returns']['2023_2026Sep']:.2f}% |")
    c, b = summaries['double__quality_momentum'], summaries['double__SPY_monthly']
    lines += ['', f"双倍费用和滑点下，组合累计{100*c['return']:.2f}%，SPY为{100*b['return']:.2f}%；组合回撤{100*c['max_close_drawdown']:.2f}%，历史留出段{100*c['block_returns']['2023_2026Sep']:.2f}%，SPY同段{100*b['block_returns']['2023_2026Sep']:.2f}%。两档成本均通过用户门槛。", '',
        '组合正常成本年化领先同口径SPY约0.51个百分点，平均实际股票仓位96.44%；SPY约99.78%。组合收益低于纯动量，不能称为收益冠军或证明加入质量提高了收益。QQQ月度账户收益更高，历史回撤35.23%。这些对照全部保留。', '',
        'SPY税前、无费用、除息日立即碎股再投资参考累计348.86%，高于组合342.19%；它不是同税费的实际资金账户。统计区间仍包含零，当前结果支持开始观察，不证明稳定超额或未来回撤上限。', '',
        '## 执行验证与观察状态', '',
        '- 5种账户×2档费用，共10个原生复核账户；重新生成目标及现金/成交量受限成交，逐日核对29,530个持仓、现金、应收款和净值状态，920笔模型成交、1,117个订单请求；最大财务差异为0。',
        '- 组合正常成本账户在2020-12-31携带2个未成交订单落盘重启，重放3,520个事件，再继续至终点完全一致。其余账户未冒称全部执行过这次历史中段重启。',
        '- 12项测试通过，包括现金不足、最低费用、事务回滚、重复事件、落盘恢复、银行假日结算、早收盘、未来/缺失/迟到数据、分红权益与修订、拆股单位、原始来源解析、五账户首个历史月的前瞻适配器一致性及版本绑定。测试成交没有进入真实前瞻账本。',
        '- 新增1个组合观察账户及SPY、QQQ、QUAL、MTUM四个独立对照，每个初始100,000美元；无合并净值，无历史收益继承。现为零持仓、零成交、零前瞻收益。',
        '- 观察进程已启动，每15分钟检查。首次有效数据须为2026-11-05拆股后完整交易日，并通过发行人同日NAV单位检查；当前仍在等待该数据，未宣称该项已通过。',
        '- 原月度规则保留：美东2026-11-30收盘后决策，12月1日开盘首次模型成交窗口。北京时间分别为12月1日05:00之后及22:30。真实采集与目标落盘晚于执行窗口时，不补造目标。',
        '- 短期亏损如实记录；前瞻收盘回撤超过35%会显示告警并继续保留固定规则观察，不暗中加入未经回测的止损。历史35%是准入标准，不是未来损失保证。',
        '- 原7个模拟账户继续运行，18个受保护配置、策略、准入及引擎文件哈希不变。没有券商认证订单或实盘部署，真实订单开关始终为false。', '',
        'QUAL、MTUM在11月5日实施4:1拆股，来源为[发行人提交的公告](https://www.sec.gov/Archives/edgar/data/1100663/000119312526414100/d54975d497.htm)。新账户从零持仓开始，避免沿用旧股数。', '',
        '首次联网探测保留了QQQ官方分红API的406失败。确认相同地址接受标准Requests请求头，修复后8个来源全部HTTP200且解析通过；QQQ返回内容与此前固定发行人文件哈希一致。修复前源码、协议、状态和请求保留，版本v2只改变采集请求头及版本验证，没有重置账户或修改收益规则。', '',
        '这是运行在本机的模型观察进程，依赖电脑和进程持续在线；当前尚无拆股后已完成市场数据或自然成交，不能据此声称券商模拟执行通过。', '',
        '## 证据与复核', '',
        '- [用户标准与原四候选复核](mandate_review.json)',
        '- [10个原生账户核对结果](native_execution/summary.json)',
        '- [本次准入记录](admission.json)',
        '- [固定前瞻观察协议](paper_protocol.json)',
        '- [只修复采集的版本v2](paper_transport_release_v2.json)',
        '- [初始运行核验](initial_runtime_verification.json)',
        '- [持续更新的观察状态](paper_runtime/status.json)',
        '- [历史原始研究及全部失败](../factor_etf_combinations_20261105_v1/README.md)', '',
        '在仓库根目录运行测试：', '',
        '```sh',
        'PYTHONPATH=agent PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 /tmp/vibe-factor-repro-20261103/bin/python -m pytest agent/research/etf_return_priority_validation_20261105_v1/test_native_adapter.py agent/research/etf_return_priority_validation_20261105_v1/test_forward.py -q --import-mode=importlib',
        '```', '',
        '`completion.json`封存本批静态源码、来源和结果。持续变化的`paper_runtime/`不属于静态封存；初始运行快照单独封存。前瞻Store校验不可变策略、引擎和事件链，每次运行同时检查适配器版本及来源哈希。原账户和历史结果不可覆盖。', '']
    (HERE / 'README.md').write_text('\n'.join(lines))
    files = {str(p): sha(p) for p in sorted(HERE.rglob('*')) if p.is_file()
             and 'paper_runtime' not in p.relative_to(HERE).parts[:1]
             and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts
             and p.name != 'completion.json'}
    completion = {'completed_at_utc': now(), 'status': 'USER_MANDATE_VALIDATED_AND_INDEPENDENT_MODEL_PAPER_STARTED',
                  'new_strategy_hypotheses': 0, 'native_validation_replays': 10,
                  'native_daily_states_verified': 29530, 'native_fills_verified': 920,
                  'native_order_requests_verified': 1117, 'tests_passed': 12,
                  'new_paper_accounts_created': 5, 'new_paper_candidates': 1, 'new_paper_controls': 4,
                  'new_forward_model_trades': 0, 'new_forward_profit': '0',
                  'orders_enabled': False, 'production_eligible': False, 'broker_authenticated': False,
                  'original_ETF_files_verified_unchanged': len(original['files']),
                  'existing_protected_files_verified_unchanged': len(protected),
                  'files': files, 'runtime_not_in_static_seal': str(RUNTIME),
                  'runtime_initial_verification_sha256': sha(HERE / 'initial_runtime_verification.json')}
    immutable_json(HERE / 'completion.json', completion)
    assert all(sha(p) == h for p, h in files.items())
    print({'status': completion['status'], 'static_files': len(files), 'completion_sha256': sha(HERE / 'completion.json')})


if __name__ == '__main__':
    main()
