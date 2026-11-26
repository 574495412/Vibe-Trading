"""Seal an inspectable report from completed native records, without rerunning accounts."""
from collections import Counter
from datetime import datetime, timezone
import difflib
from pathlib import Path
import sqlite3

from common import HERE, ROOT, read, save, sha

NAMES = {
    'momentum': '动量 M', 'residual': 'FF3 残差 R',
    'momentum_residual': 'M＋R', 'combined': '原有 M＋A＋F',
    'combined_residual': '原有组合＋R', 'benchmark': 'SPY',
}
BATCHES = ['preflight_v1', 'preflight_v2', 'default_controls_v1',
           'legacy_gross_controls_v1', 'accounts_v1']


def main():
    verified = read(HERE / 'runtime/accounts_v1/verified.json')
    screen = read(HERE / 'screen_summary.json')
    gates = read(HERE / 'gates.json')
    uncertainty = read(HERE / 'uncertainty.json')
    parity = read(HERE / 'financial_parity.json')
    assert verified['all_complete'] and verified['actual_benches'] == 24
    assert screen['calls'] == 27 and screen['future_perturbation_passed']
    assert len(parity['checks']) == 112
    assert not any(g['joint_gate'] for g in gates.values())
    # Current runs and their archived owning implementation must agree. Old
    # preflight versions remain archived; they are not asserted to be current.
    manifest = read(HERE / 'runtime/accounts_v1/batch_manifest.json')
    prepared = Path(manifest['prepared'])
    assert sha(prepared / 'prepared.json') == manifest['prepared_sha256']
    prep = read(prepared / 'prepared.json')
    inputs = {**prep['source_and_input_hashes'],
              **prep['markets']['US']['input_hashes'],
              **manifest['source_hashes']}
    for file, digest in inputs.items():
        assert sha(file) == digest, file
    for file, digest in manifest['source_hashes'].items():
        archive = HERE / 'runtime/accounts_v1/owner_sources' / Path(file).relative_to(ROOT)
        assert sha(archive) == digest, archive
    readback = []
    for name in BATCHES:
        batch = HERE / 'runtime' / name
        accounts = read(batch / 'accounts.json')
        with sqlite3.connect((batch / 'strategy_store.db').as_uri() + '?mode=ro&immutable=1', uri=True) as db:
            db.row_factory = sqlite3.Row
            assert db.execute('pragma integrity_check').fetchone()[0] == 'ok'
            statuses = dict(db.execute('select status,count(*) from artifacts group by status'))
            assert set(statuses) == {'disabled'}
            benches = db.execute('select count(*) from bench_history').fetchone()[0]
            successes = sum(a['status'] == 'ok' for a in accounts)
            assert benches == successes
            for row in accounts:
                state = read(Path(row['run_dir']) / 'state.json')
                if row['status'] == 'ok':
                    assert state['status'] == 'success'
                    bench = db.execute('select * from bench_history where artifact_id=?', [row['artifact_id']]).fetchall()
                    assert len(bench) == 1 and bench[0]['run_dir'] == row['run_dir']
                    if name == 'accounts_v1':
                        audit = next(a for a in verified['accounts'] if a['key'] == row['key'])
                        assert abs(bench[0]['annual_return'] - audit['native_annual_return']) < 1e-10
                        assert abs(bench[0]['max_drawdown'] - audit['max_drawdown']) < 1e-10
                else:
                    assert state['status'] != 'success'
            hypotheses = read(batch / 'hypotheses.json')
            if name == 'accounts_v1':
                rejected = {h['hypothesis_id'] for h in hypotheses if h['status'] == 'rejected'}
                expected = {a['hypothesis_id'] for a in accounts if a['policy'] in gates}
                assert rejected == expected and len(rejected) == 8
            readback.append(dict(batch=name, attempts=len(accounts), successes=successes,
                                 actual_benches=benches, artifact_status_counts=statuses,
                                 hypothesis_status_counts=dict(Counter(h['status'] for h in hypotheses)),
                                 sqlite_integrity='ok', database_sha256=sha(batch / 'strategy_store.db'),
                                 hypotheses_sha256=sha(batch / 'hypotheses.json')))
    assert sum(r['attempts'] for r in readback) == 41
    assert sum(r['actual_benches'] for r in readback) == 36
    assert sum(r['artifact_status_counts']['disabled'] for r in readback) == 61
    save(HERE / 'lifecycle_readback.json', readback)

    rows = verified['accounts']
    def account(policy, cost):
        return next(a for a in rows if a['policy'] == policy and a['cost'] == cost and a['claim'] == 'zero')
    table = ['| 策略 | 标准成本年化 | 最大回撤 | 压力成本年化 | 最大回撤 |',
             '|---|---:|---:|---:|---:|']
    for policy, label in NAMES.items():
        a, b = account(policy, 'standard'), account(policy, 'stress')
        table.append(f"| {label} | {a['calendar_cagr']:.2%} | {a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {b['max_drawdown']:.2%} |")
    ci = ['| 新组合 / 对照 | 成本 | 年化收益差 | 局部八项比较调整后 95% 区间 |',
          '|---|---|---:|---:|']
    for r in uncertainty['results']:
        if not r['primary']:
            continue
        interval = next(i for i in r['result']['intervals'] if i['family_size'] == 8)
        assert not interval['positive_lower_bound']
        ci.append(f"| {NAMES[r['candidate']]} / {NAMES[r['control']]} | {r['cost']} | {100*r['result']['cagr_spread']:+.2f} 个百分点 | [{100*interval['cagr_spread_lower']:+.2f}, {100*interval['cagr_spread_upper']:+.2f}] |")
    predictions = ['| 原始因子 / 固定组合 | 月度 IC | IR | 正 IC 比例 |', '|---|---:|---:|---:|']
    for row in screen['results']:
        if row['split'] == 'all' and row['factor'] in ['raw_momentum', 'raw_acceleration', 'raw_filing', 'raw_residual', 'momentum_residual', 'combined', 'combined_residual']:
            r = row['result']
            predictions.append(f"| {row['factor']} | {r['ic_mean']:.6f} | {r['ir']:.4f} | {r['ic_positive_ratio']:.2%} |")
    save(HERE / 'results.json', dict(accounts=rows, gates=gates, lifecycle=readback,
                                   primary_uncertainty=[r for r in uncertainty['results'] if r['primary']],
                                   calendar_cagr_and_native_annual_return_are_distinct=True,
                                   independent_oos=False, production_eligible=False))
    report = '''# FF3 月度残差动量：原生研究结果

本轮完成数据补充、一个新因子、两个预先固定的组合、原生预测诊断和完整账户矩阵。M＋R 改善单纯动量的历史收益与回撤，但预测力门槛和收益差不确定性检验未通过；把 R 加入原有 M＋A＋F 后收益下降、回撤扩大。两个新增组合均拒绝晋级，保留失败，不调整符号、权重或窗口挽救结果。更广泛研究目标仍未完成。

## 可比账户结果

2024-01-02 至 2026-09-30，USD 10,000，现金整股、无杠杆，月末信号、下个 XNYS 开盘执行，Top10、最多一次主动替换；结算、公司行动与期末清仓走项目原生账户模块。标准成本为每边佣金 0.3%（最低 USD1）及滑点 0.1%，压力成本全部翻倍。采用固定 2022 年 495 标签股票池，M/A/R 共同合格股票每月 429–455（中位数 438）；503 是包含承继股票等在内的行情加载集合，不能称作 503 个选股候选。

TABLE

这里的年化按实际日历区间计算；原生引擎自身的年化字段及实际 bench 原值另存 `results.json`，二者不混用。gross/zero 是未知现金权利估值情景，均已运行；本轮已知本金单独表达后，12 对账户的六类财务文件全部相同。

50.88% 是原有组合在本轮新窗口和共同合格股票池上的历史参考，并非新增因子的收益提升，也不能直接与旧研究不同窗口/资格的 40.08% 排名。原有组合在本轮两种成本下均优于 M＋R 的收益及回撤；表中所有结果都不是独立样本外或实际交易收益。

## 新因子与数据

固定来源为 [OpenSourceAP 提交 9f053398](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/ZZ1_ResidualMomentum6m_ResidualMomentum.py)，GPLv2，仅作源方法核对，未复制或执行其外部代码。另核对 [Residual Momentum 原论文](https://repub.eur.nl/pub/22252/ResidualMomentum-2011.pdf) 第 10–13 页，没有声称读完 61 页或复现论文股票池及多空组合。

新注册因子 `core_ff3_residual_momentum_36_11` 对每个时点之前的 36 个完整月做含截距 FF3 超额收益回归，仅取当次回归末端残差，再以连续 11 个末端残差的均值除样本标准差。决策月 t 的月度输入已滞后一个日历月，至少需要 46 个完整连续滞后月；遗漏月份不压缩，非普通公司行动月份遮罩，缺失值不填零。实现针对固定来源的末端残差序列，不把一次回归内的残差向量冒充它，也不是现有日频 CAPM 残差代理。

补充并冻结 [French 月度 FF3/RF 数据](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html)（202609 CRSP 版本表头）、来源代码、论文原件和来源说明，实际 SHA256 见 `sources.json` / `source_review.json`。月收益由完整 XNYS 日频总收益网格复合，百分比单位转小数；年频行、哨兵值、月内缺日、日历断档均有校验。French 当前 CIZ 口径、股票复权版本及历史公布时点仍有条件，不能声称原时点数据版本认证或 CRSP 股票级复现。

加载区间恢复至 2023-03-31，评价起点仍为 2024-01-02；保留已停止交易标签的历史行情，不删除 ATVI/DISH/PHIN 来绕过加载错误。修复前后共有的 4,164,840 个输入数值完全一致。早期失败及修复依据见 `preparation_rejections.json`、`loading_clock_repair.json` 和对应日志。

## 原生预测诊断

通过 Registry / `factor_analysis` 完成 27 次调用（9 个原始/排名/组合面板 × 全期/训练/回放），读取 IC 序列和五组收益曲线并独立核算。33 个不重叠相邻月末标签：2024 年 12 个，2025 年至 2026 年 9 月 21 个；标签不是固定 21 个交易日，也不能替代月度账户收益。

PREDICTIONS

原始残差因子与动量的平均截面排名相关约 0.764，并不独立。未来股票收益及 FF 输入扰动不改变此前因子值；标签核对最大误差 2.22e-15。预先固定门槛要求新因子及新组合在全期、训练、回放均满足 IC>0.03、IR>0.5、正 IC 比例>55%、至少 12 期；两个候选均未通过，分组曲线详见 `group_evaluation.json`，不把分组长短差额当作可执行现金组合。

## 收益差的不确定性

从实际原生净值提取 33 个月净收益，保留首期和期末成本；调用原生 `backtest.validation.paired_block_bootstrap`，主块长 6 个月、敏感性 3/12 个月、每项 100,000 次、固定种子 20261111。八项局部比较调整后的主结果如下。

UNCERTAINTY

所有主区间跨零。M＋R 通过描述性经济门槛；原有组合＋R 未通过；两者都未通过预测及不确定性门槛。这里不是全部历史搜索次数校正，也没有把重采样比例解释成未来盈利概率。2025 年后的“回放”已被观察过，不称独立样本外。

## WRK 现金＋股票合并与原生扩展

补充 [原始合并条款 425](https://www.sec.gov/Archives/edgar/data/2005951/000110465924061213/tm2414246d6_425.htm)、[完成 8-K](https://www.sec.gov/Archives/edgar/data/2005951/000110465924078355/tm2418700d1_8k.htm) 及其 SEC 索引。正常非异议 WRK 股每股一股 SW 加 USD5；法律完成日 2024-07-05，模型处理日 07-08。SEC 完成披露实际接受于 07-08 21:27:43Z，不能用于当日开盘，严格校验的拒绝记录已保留。

开盘前完成可得性采用 [发行人撰写的 BusinessWire / Nasdaq 原文](https://www.nasdaq.com/press-release/smurfit-westrock-makes-its-debut-new-york-and-london-2024-07-08)：明确 06:30 EDT，再加固定一小时延迟，为 11:30Z。当前网页时间仅提供条件性来源证据，未经历史传播认证。05-14 的原始条款确定现金/股票比例，不能单独证明交易已完成。

新增原生 `us_known_mixed_merger_cash_contract=True` 显式开关，默认关闭；USD5 固定本金单列不可支用应收，到账日期未知、利息为零，不猜 T+N，不从未知权利估值开关把已知本金清零。股票沿既有研究交付/下一交易日清算模型，未认证实际托管交付。标准 R 和 M＋R 各持有 19 股，因此各记 USD95 及 19 股 SW；最终现金日记账仍锁住应收。CTLT/EA 等沿已有原生合约，未改其原始证据。

新增合约改变原先未完整表达的账务及随后的仓位路径，不能将这部分收益变化归为 alpha。30 个默认关闭控制文件与旧实现逐字节一致，10 个启用已知本金文件与旧 gross 财务路径一致，72 个主矩阵 gross/zero 文件一致，共 112 项。公司行动元数据在启用合约时有意不同。此扩展及 FF3 加载/因子是本地原生接口扩展，不称上游官方已提供的策略，也不是可恢复的券商事务或实盘交付证明。

## 执行与验收证据

主矩阵 24/24 原生回测成功，实际 SQLite `bench_history` 24 条；使用 hypothesis→configuration→SignalEngine→backtest→链接→bench 链，非外部账户登记。独立核对 8,317,608 个目标单元、4,074 次成交、16,536 行净值，最大净值误差 7.28e-12、现金误差 3.64e-12。

含失败预检和默认行为控制，共 41 次账户尝试：5 次因缺失标签加载失败、36 次成功并有实际 bench。它们不是 41 个独立因子试验。五个隔离数据库共 61 项注册全部 disabled；主矩阵的 8 个新增组合假设均已通过原生接口标记 rejected，数据库与假设原件回读见 `lifecycle_readback.json`。旧预检 owner 版本已归档，不把旧文件的校验值改成新实现。

验证合计 190 项测试通过：FF3/Registry 18、混合/现金合并及美股账户 103、共享现金/港股回归 69。首次测试及准备失败日志原样保留。未提交订单、未修改服务或模拟盘账户。固定 2022 股票池的选择偏差、历史数据版本与传播时点、容量、真实支付/交付、独立未来验证仍待解决；本轮结果不支持晋级。

## 复查入口

- `protocol.json` / `freeze_receipt.json` / `protocol_metadata_fix.json`：原始冻结及仅缩短因子 ID 的修复；没有重置原冻结摘要。
- `results.json` / `gates.json` / `uncertainty.json`：全部账户、门槛和区间。
- `runtime/accounts_v1/verified.json`、每个 run 的 `state.json` / `bench_readback.json` / `artifacts/`：实际原生执行和账务。
- `financial_parity.json` / `mixed_cash_amendment.json` / `wrk_sources.json`：默认路径、来源时钟、现金股权拆分及修复边界。
- `native_owner_patch.diff` / `completion.json`：本轮拥有模块变化与最终文件摘要。行情、原件、缓存和账簿在忽略的 `runtime/` 保留；这不是独立的新模拟器。

从仓库根目录复查已有结果：`.venv/bin/python agent/research/residual_ff3_native_20261111_v1/report.py`。此命令只读原生数据库/账户和已冻结输入并更新报告封存；不要在未知版本下重跑旧预检并覆盖其归档。
'''
    report = report.replace('TABLE', '\n'.join(table)).replace('PREDICTIONS', '\n'.join(predictions)).replace('UNCERTAINTY', '\n'.join(ci))
    (HERE / 'README.md').write_text(report)
    changes = []
    for before, after in [
        (HERE / 'runtime/owner_sources/before_mixed_extension/us_cash_account.py', ROOT / 'agent/backtest/engines/us_cash_account.py'),
        (HERE / 'runtime/owner_sources/before_mixed_extension/SKILL.md', ROOT / 'agent/src/skills/strategy-dev-manager/SKILL.md'),
        (HERE / 'runtime/owner_sources/before/test_core_registry.py', ROOT / 'agent/tests/factors/test_core_registry.py'),
    ]:
        changes.extend(difflib.unified_diff(before.read_text().splitlines(True), after.read_text().splitlines(True), fromfile=str(before.relative_to(ROOT)), tofile=str(after.relative_to(ROOT))))
    for rel in ['agent/backtest/engines/known_mixed_merger_cash.py', 'agent/backtest/loaders/monthly_ff3_inputs.py',
                'agent/src/factors/zoo/core/ff3_residual_momentum_36_11.py',
                'agent/tests/test_known_mixed_merger_cash.py', 'agent/tests/factors/test_ff3_endpoint_residual_momentum.py']:
        changes.extend(difflib.unified_diff([], (ROOT / rel).read_text().splitlines(True), fromfile='/dev/null', tofile=rel))
    (HERE / 'native_owner_patch.diff').write_text(''.join(changes))
    artifacts = {str(p.relative_to(ROOT)): sha(p) for p in HERE.iterdir() if p.is_file() and p.name not in ['completion.json']}
    for name in BATCHES:
        batch = HERE / 'runtime' / name
        for file in ['accounts.json', 'completion.json', 'batch_manifest.json', 'strategy_store.db', 'hypotheses.json', 'retirement_receipts.json', 'verified.json', 'verified_preflight.json', 'evaluation_lifecycle_receipts.json']:
            p = batch / file
            if p.exists():
                artifacts[str(p.relative_to(ROOT))] = sha(p)
    for r in rows:
        run = Path(r['run_dir'])
        for p in [run/'state.json', run/'config.json', run/'run_card.json', run/'bench_readback.json', *sorted((run/'artifacts').glob('*'))]:
            if p.is_file():
                artifacts[str(p.relative_to(ROOT))] = sha(p)
    save(HERE / 'completion.json', dict(
        sealed_at=datetime.now(timezone.utc).isoformat(), campaign=HERE.name,
        stage='completed_historical_experiment_rejected_for_promotion',
        factor_analysis_calls=27, main_accounts=24, main_actual_benches=24,
        total_account_attempts=41, total_actual_benches=36, disabled_artifacts=61,
        rejected_candidate_hypotheses=8, tests_passed=190, financial_byte_checks=112,
        current_input_hashes_checked=len(inputs), main_owners_archived_and_verified=True,
        broader_goal_complete=False, independent_oos=False, production_eligible=False,
        orders_submitted=0, services_changed=0, file_hashes=artifacts))
    print('REPORT_SEALED', len(artifacts), 'files; 24 main benches; 8 rejected hypotheses; 61 disabled artifacts', flush=True)


if __name__ == '__main__':
    main()
