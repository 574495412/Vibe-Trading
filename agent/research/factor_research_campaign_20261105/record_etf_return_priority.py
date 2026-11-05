"""Record explicit user-mandate promotion without counting replays as new ideas."""
from datetime import datetime, timezone
import json
from pathlib import Path
from .record_execution_and_components import read, save, sha

HERE = Path(__file__).resolve().parent


def run():
    evidence = HERE.parent / 'etf_return_priority_validation_20261105_v1/completion.json'
    assert sha(evidence) == '1beeab575aea7dcb5899eb021379ab9c6ddb820a2fd35cfe3619ca644e3c1507'
    receipt = read(evidence)
    assert all(sha(p) == h for p, h in receipt['files'].items())
    state = read(HERE / 'status.json')
    assert state['candidate_combinations'] == 23 and 'etf_return_priority_validation' not in state
    save(HERE / 'before_etf_return_priority_status.json', state)
    old_report = (HERE / 'README.md').read_text()
    with (HERE / 'before_etf_return_priority_README.md').open('x') as stream:
        stream.write(old_report)
    state.update(checked_at_utc=datetime.now(timezone.utc).isoformat(),
        goal_status='USER_MANDATE_CANDIDATE_VALIDATED_AND_INDEPENDENT_MODEL_PAPER_STARTED',
        unit_tests_passed=state['unit_tests_passed'] + receipt['tests_passed'],
        new_paper_accounts_created=5, new_paper_candidate_accounts_created=1,
        new_paper_control_accounts_created=4,
        etf_return_priority_validation={
            'completion': str(evidence), 'sha256': sha(evidence),
            'role': 'Retrospective reassessment under explicitly confirmed return/DD35 mandate; unchanged candidate rules; original balanced failures preserved.',
            'user_reply_question_id': 'call_1edc766044b14e5d9dda9dbb9e941acd:0',
            'ETF_candidates_reviewed': 4, 'qualified_candidate': 'quality_momentum',
            'new_candidate_hypotheses': 0, 'native_revalidation_accounts': 10,
            'native_daily_states_verified': 29530, 'native_model_fills_verified': 920,
            'native_order_requests_verified': 1117,
            'initial_forward_fills': 0, 'initial_forward_profit': 0,
            'first_decision_session': '2026-11-30', 'first_execution_session': '2026-12-01',
            'observation_status': str(evidence.parent / 'paper_runtime/status.json'),
            'broker_authenticated': False, 'production_eligible': False,
            'statistical_alpha_or_best_combination_proven': False},
        next_work='Independent model-paper cohort is admitted and running with zero initial trades/profit. Observe future completed sessions and original monthly targets against all four controls. Historical35percent is not a future loss guarantee. No automatic live promotion. Existing23candidate results retained; no registered research is unfinished. Quarterly EQ/SQ inputs remain available for a separate future preregistered study and are not counted as combinations.',
        recording_code=str(Path(__file__).resolve()), recording_code_sha256=sha(__file__))
    (HERE / 'status.json').write_text(json.dumps(state, indent=2, ensure_ascii=False) + '\n')
    report = old_report
    before = '目标尚未达成：寻找在完整含成本账户中优于可交易宽基、且有新增组合价值的策略。现有三批完整研究及四批宽基含成本首轮筛选已完成，累计评估23种候选组合，尚未找到满足目标的新组合。没有启动新模拟账户或真实订单。'
    after = '本轮已完成到用户明确授权的模拟观察阶段。用户最新确认“收益优先、争取跑赢标普、历史最大回撤35%以内”后，对既有ETF族另立标准复核：质量QUAL＋动量MTUM各50%的月度组合通过两档成本及原历史留出段，随后10个原生执行复核账户全部通过。已启动1个组合和4个对照的独立本地模型观察账户，目前零持仓、零成交、零前瞻收益；真实订单仍关闭。此前三批完整研究及四批宽基筛选累计23种候选的结果全部保留，10次原生复核不计为新策略。'
    assert before in report; report = report.replace(before, after, 1)
    report = report.replace('旧21种组合不重新评判。', '当时旧21种组合没有重新评判；用户最新明确风险偏好后的ETF另列复核见本文新准入记录。', 1)
    report = report.replace('共34个独立离线账户；未声明与原生模拟引擎一致。',
                            '共34个独立离线账户；原封存时未声明原生引擎一致。现在另行完成其中5种账户×2档费用的原生一致性验证，保留原34账户不覆盖。', 1)
    before = '上述已封存ETF族的“收益优先且回撤不超过35%”保留为当时的另列诊断，未事后替换原均衡门槛。后续现金流估值新族在收益生成前按用户“放宽标准”采用收益优先门槛；两个研究版本分开。历史结果已经查看，时间分块不是全新独立样本外，尚未证明稳定组合增益。'
    after = '原ETF族均衡门槛及统计检验失败完整保留。用户后来明确选择收益优先和35%历史回撤标准，因此新增单独的事后偏好复核及原生执行验证版本，组合由此准入模型模拟观察；没有改写原候选、成本、窗口或旧结果。历史结果已被查看，时间分块不是全新独立样本外，仍未证明稳定超额或相对纯动量的组合收益增益。此前现金流估值新族是在收益生成前采用收益优先门槛，两个过程不可混称。'
    assert before in report; report = report.replace(before, after, 1)
    report = report.replace('当前ETF前瞻方案仅为设计，尚未准入或运行。',
                            'ETF组合现已按用户明确的新门槛通过原生验证并启动独立模型观察；原7个账户不变。', 1)
    report = report.replace('下一步事前固定有限的新组合、季度共同范围和单因子对照，再计算账户收益；尚未注册季度组合或计算其账户收益。',
                            '季度组合尚未注册或计算收益，保留为后续可开展的独立研究。当前已交付的工作是ETF组合准入及独立模型观察，首个正常月度决策为美东2026-11-30收盘；没有未完成的已注册研究组合。', 1)
    marker = '## 证据入口\n\n'
    assert marker in report
    report = report.replace(marker, marker + '- [收益优先复核、原生验证与独立模型观察](/Users/chrise/GitHub/Vibe-Trading/agent/research/etf_return_priority_validation_20261105_v1/README.md)\n', 1)
    (HERE / 'README.md').write_text(report)
    print({k: state[k] for k in ['goal_status', 'candidate_combinations', 'new_paper_accounts_created', 'unit_tests_passed']})


if __name__ == '__main__':
    run()
