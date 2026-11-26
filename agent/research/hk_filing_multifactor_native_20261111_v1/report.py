"""Publish the failed frozen HK candidate with actual native evidence."""
from pathlib import Path
from common import HERE, ROOT, read, save, sha


def main():
    results = read(HERE / 'results.json'); screen = read(HERE / 'screen_summary.json')
    labels = read(HERE / 'label_audit.json'); validation = read(HERE / 'validation.json')
    assert len(results['accounts']) == 12 and all(r['complete'] for r in results['accounts'])
    assert results['decisions']['HK_filing']['historical_candidate'] is False
    for source in [results['audit_sources'], labels['source_hashes'], validation['files']]:
        for path, digest in source.items():
            assert sha(path) == digest, path
    table = ['| 规则 | 标准净年化 | 压力净年化 | 标准最大回撤 | 压力最大回撤 |', '|---|---:|---:|---:|---:|']
    for name, policy in [('动量＋财报反应', 'filing'), ('纯动量', 'momentum'), ('2800.HK', 'benchmark')]:
        standard, stress = [next(r for r in results['accounts'] if r['policy'] == policy and r['cost'] == cost and r['claim'] == 'zero') for cost in ['standard', 'stress']]
        table.append(f"| {name} | {standard['calendar_cagr']:.2%} | {stress['calendar_cagr']:.2%} | {-standard['max_drawdown']:.2%} | {-stress['max_drawdown']:.2%} |")
    factors = ['| 信号 | 切片 | 有效IC月数 | 平均Rank IC | IR | 描述性门槛 |', '|---|---|---:|---:|---:|---|']
    for name in ['core_filing_response_excess_return', 'filing']:
        for split in ['all', 'train', 'replay']:
            row = next(r for r in screen['results'] if r['factor'] == name and r['split'] == split)
            result = row['result']
            factors.append(f"| {'财报反应' if name.startswith('core_') else '动量＋财报反应'} | {split} | {result.get('ic_count', 0)} | {result.get('ic_mean', 0):+.6f} | {result.get('ir', 0):+.4f} | {'通过' if row['descriptive_gate'] else '未通过'} |")
    text = f'''# 港股动量＋财报反应：原生研究结果

**本候选拒绝。** 元数据补齐后，固定正向财报反应并未改善同合同动量账户：净年化更低、回撤更大；压力成本下还低于2800.HK。预测门槛与经济门槛均未通过，没有翻转因子方向、调权重、删股票或修改窗口救回结果。

## 账户结果

2021-01-04至2026-09-30，本金HKD100,000，固定十股池，69个月末决策、下一交易日开盘。股票组合前三等权80%目标预算，2800.HK 100%目标，500股ETF整手；沿用各股票整手、T+2结算、前日量0.1%容量上限、原生公司行动和期末清仓。标准综合费用50bp／最低HKD15、滑点10bp；压力三项翻倍。费用是明确的研究情景，不是经纪逐项账单。

{chr(10).join(table)}

gross／zero应收情景均完成，六组配对的42个财务文件逐字节相同，表中报告一次，不能算成独立统计重复。全部12账户实际bench均记录。最大回撤为逐日收盘NAV含初始本金的回撤，年化按365.25／日历跨度；原生252-bar年化另存，不能混用。

组合在2024年起的历史重放段净收益为标准24.84%、压力20.60%；同合同动量为38.99%／32.37%，2800.HK为54.64%／54.26%。组合相对动量的全段年化增量约−5.52／−5.74个百分点，不是成本后增益。

目标80%不等于实际80%敞口：组合标准／压力日均股票敞口约46.01%／41.12%，纯动量约48.18%／47.58%；整手、费用、结算现金、分红应收及实际成交共同影响路径。不能把全部账户差额解释为财报因子的因果贡献。组合标准／压力实际成交109／99笔，模型综合费用约HKD12,259.88／19,631.22。

## 因子与时间标签

来源为[前批港交所披露补数](../hkex_filing_data_20261111_v1/README.md)：12,207条元数据、358条精确分类结果披露、454个已核对时钟与价格端点。施加共同动量资格后有432个财报单元进入69个月的信号面板；财报与动量的截面Rank相关均值约−0.0321，未触发0.99同义因子停止条件。低相关本身没有带来收益。

使用现有core_momentum_252_21及core_filing_response_excess_return，各自百分位排名后由原生combine_factors等权。没有合格财报时，原生可用分量归一回到动量。四个完整收盘价只跨三个收盘到收盘区间；这是已完成申报反应的局部输入，不是标准盈余惊喜或原论文精确复现。

{chr(10).join(factors)}

共12次原生factor_analysis：两项成分和两项执行分数，各有all／train／replay。纯动量原值和百分位排名是单调变换控制，不是两个独立新因子。每次实际IC序列用SciPy独立核对，保留全部分组曲线。分组结果是无费用预测标签诊断，不是可执行账户。

月度标签使用相邻决策日的原生dividend_holding_labels，真实跨度为17～23个交易日；末个标签结束于2026-09-30。不用固定21日替代月度持有，不把重叠前瞻收益复利。2024-01-01为历史切分：标签结束严格早于该日才进入train，决策在该日起才进入replay；跨界标签不进入两段，all仍保留。已观察历史重放不是独立样本外。

独立按名义收盘、区间内有权分红及标签末端已知FX/现金应收重建4,818个序列化标签单元（重复读取计数），对应665个唯一已用单元；最大差异约{labels['maximum_arithmetic_error']:.3g}。两项不支持公司行动标签保持UNKNOWN，没有虚构交付现金。未来价格扰动不改变过去分数。

## 原生所有者与验证

当前工作区pyproject版本0.1.18，HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64，另有既有和本轮本地修改。所有者为factor-research、strategy-dev-manager和实际Registry／combination／backtest工具；走hypothesis→配置→SignalEngine→backtest→link→SQLite真实bench，使用隔离研究库。输入准备、独立核验和报告没有替代原生账户引擎。

财报因子只把元数据universe扩为US/HK并说明本地输入边界，compute AST与归档原版完全相同，没有新增同义因子。旧源码原字节封存在runtime/owner_sources，旧实验散列不重写；因此旧研究回放应使用其封存版本。该扩展是本地原生支持，不宣称上游已提供港股发布数据库或盈利策略。

70项相关测试通过。独立逐账户核对{results['verification']['equity_rows']:,}行净值、{results['verification']['fills']:,}笔成交、{results['verification']['target_cells']:,}个目标单元；最大NAV／现金差异约{results['verification']['maximum_nav_error']:.3g}／{results['verification']['maximum_cash_error']:.3g}港元。实际12条bench、12策略和2因子登记均已核对；14项登记均disabled，失败候选假设保留rejected，对照保留exploring。

两个腾讯未知实物配送日期，本批所有账户的前一日及当日持仓均为零；这是未触发，不是已验证该交付合约。当前检索版本、历史取消／修订时钟、发行人沿革、税务／实际券商入账／托管仍有条件限制。

## 保留失败与复现

准备目录inputs_v1/v2/v3因索引名称校验问题停止，未生成收益账户；原脚本与日志保留，修正只统一标签元数据，没有改变数值规则。主输入为inputs_v4，主账户为accounts_v1。所有原账户、工具回执、账本、报价与源散列均留在本地ignored runtime。

本候选的研究闭环已完成并明确拒绝；它没有取得paper或live资格。原美股三因子较高历史收益及其跨零配对区间保持原样，港美股总目标仍未完成。本轮没有下单、部署或改动运行服务。

复现输入与账户应使用新目录，不能覆盖本批：prepare.py --batch inputs_NEW；run_native.py --prepared inputs_NEW --batch accounts_NEW --markets HK。verify.py、audit_labels.py当前绑定封存主批次，复现时应显式指定新的只读核验路径，而不是覆盖旧报告。旧来源字节不可用时应报告来源变化。

[冻结计划](FROZEN_PLAN.md) · [协议](protocol.json) · [因子诊断](screen_summary.json) · [实际账户与门槛](results.json) · [标签核验](label_audit.json) · [验证与字节对照](validation.json) · [封存](completion.json)
'''
    (HERE / 'README.md').write_text(text)
    files = [*HERE.glob('*.py'), *[HERE / n for n in ['protocol.json', 'FROZEN_PLAN.md', 'screen_summary.json', 'results.json', 'label_audit.json', 'validation.json', 'README.md']],
             ROOT / 'agent/src/factors/zoo/core/filing_response_excess_return.py', ROOT / 'agent/tests/factors/test_filing_response_excess_return.py']
    save(HERE / 'completion.json', {'native_accounts': 12, 'actual_sqlite_bench': 12, 'native_factor_analysis': 12,
        'tests_passed': 70, 'historical_candidate': False, 'predictive_gate': False, 'economic_gate': False,
        'claim_financial_parity_pairs': 6, 'account_verification': results['verification'], 'label_verification': labels,
        'compute_ast_unchanged': True, 'historical_vintage_certified': False, 'independent_oos': False,
        'production_eligible': False, 'broader_goal_complete': False, 'orders_submitted': 0, 'services_changed': 0,
        'files': {str(p): sha(p) for p in files}})
    print('REPORT_SEALED: HK candidate rejected, broader research goal remains incomplete', flush=True)


if __name__ == '__main__':
    main()
