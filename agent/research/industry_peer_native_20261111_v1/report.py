"""Close the campaign from actual native diagnostics, ledgers and bench readbacks."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import sqlite3

from common import HERE, ROOT, read, save, sha

LABELS = {'momentum':'纯动量 M','industry':'纯行业动量 P','momentum_industry':'M＋P',
          'combined':'原三因子 B（M＋A＋F）','combined_industry':'B＋P','benchmark':'SPY'}


def pct(x):
    return f'{100*x:.2f}%'


def pp(x):
    return f'{100*x:+.2f}'


def verify_lifecycle(out, rows, candidates, expected_benches):
    wal=out/'strategy_store.db-wal'
    assert not wal.exists() or wal.stat().st_size==0, 'Require no uncheckpointed SQLite data before sealing'
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?immutable=1',uri=True) as db:
        benches=db.execute('select count(*) from bench_history').fetchone()[0]
        assert benches==expected_benches
        assert db.execute("select count(*) from artifacts where status='disabled'").fetchone()[0]==28
        assert db.execute('select count(*) from artifacts').fetchone()[0]==28
    statuses={h['hypothesis_id']:h['status'] for h in read(out/'hypotheses.json')}
    assert len(statuses)==len(rows)==24
    for row in rows:
        assert statuses[row['hypothesis_id']]==('rejected' if row['policy'] in candidates else 'exploring')
    return dict(benches=benches,artifacts_disabled=28,hypothesis_status_counts=dict(Counter(statuses.values())))


def seal(paths, expected):
    index={}
    cache={}
    for p in sorted(set(paths)):
        s=p.stat()
        identity=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        digest=cache.get(identity)
        if digest is None:
            h=hashlib.sha256()
            with p.open('rb') as stream:
                for block in iter(lambda:stream.read(1024*1024),b''):
                    h.update(block)
            digest=cache[identity]=h.hexdigest()
        assert str(p) not in expected or expected[str(p)]==digest, p
        index[str(p.relative_to(ROOT) if p.is_relative_to(ROOT) else p)]=dict(sha256=digest,bytes=s.st_size)
    return index


def main():
    old=HERE/'runtime/accounts_v1'
    out=HERE/'runtime/accounts_v2'
    protocol=read(HERE/'protocol.json')
    result=read(out/'verified.json')
    old_result=read(old/'verified.json')
    assert result['all_complete'] and result['actual_benches']==24 and not result['failures']
    rows=result['accounts']
    screen=read(HERE/'screen_summary.json')
    group=read(HERE/'group_evaluation.json')
    headers=read(HERE/'header_verification.json')
    quotes=read(HERE/'proxy_quote_alignment.json')
    compare=read(HERE/'batch_comparison.json')
    uncertainty=read(HERE/'uncertainty.json')
    gates=read(HERE/'gates.json')
    assert screen['calls']==len(group)==27 and screen['decisions']==42
    assert set(gates)=={'momentum_industry','combined_industry'}
    assert all(not g['joint_gate'] and not g['predictive_gate'] for g in gates.values())
    lifecycle={old.name:verify_lifecycle(old,old_result['accounts']+old_result['failures'],set(),20),
               out.name:verify_lifecycle(out,rows,set(gates),24)}
    assert lifecycle[out.name]['hypothesis_status_counts']=={'rejected':8,'exploring':16}
    freeze=read(HERE/'freeze_receipt.json')
    assert sha(HERE/'protocol.json')==freeze['protocol_sha256']
    tests={}
    for name in ('header_tests_v2.log','factor_tests_v2.log','input_tests_v2.log','cil_tests_v5.log'):
        (passed,)=re.findall(r'(\d+) passed', (HERE/name).read_text())
        tests[name]=int(passed)
    assert tests=={'header_tests_v2.log':47,'factor_tests_v2.log':35,'input_tests_v2.log':20,'cil_tests_v5.log':125}
    accounts={(r['policy'],r['cost'],r['claim']):r for r in rows}
    account_table=[]
    for p,name in LABELS.items():
        a=accounts[p,'standard','zero']
        b=accounts[p,'stress','zero']
        account_table.append(f"| {name} | {pct(a['calendar_cagr'])} | {pct(a['max_drawdown'])} | {pct(b['calendar_cagr'])} | {pct(b['max_drawdown'])} |")
    findings=[]
    for p,c in protocol['economic_gate']['candidate_pairs'].items():
        a,b=[accounts[x,'standard','zero'] for x in (p,c)]
        g=gates[p]
        failures=[key for key in g['comparisons'][0]['checks'] if not all(r['checks'][key] for r in g['comparisons'])]
        findings.append(f"- {LABELS[p]}：标准成本相对 {LABELS[c]} 的年化差 **{pp(a['calendar_cagr']-b['calendar_cagr'])} 个百分点**，最大回撤变化 {pp(a['max_drawdown']-b['max_drawdown'])} 个百分点（负值表示回撤加深）。经济、预测和局部统计门槛：{g['economic_gate']}／{g['predictive_gate']}／{g['local_uncertainty_gate']}；未通过的经济条目：`{', '.join(failures)}`。")
    ic=[]
    for r in screen['results']:
        if r['split']!='all':
            continue
        m=r['result']
        ic.append(f"| {r['factor']} | {m['ic_mean']:+.5f} | {m['ir']:+.3f} | {pct(m['ic_positive_ratio'])} |")
    primary=[r for r in uncertainty['results'] if r['primary']]
    assert len(primary)==8
    intervals=[]
    for r in primary:
        x=r['result']
        i=next(y for y in x['intervals'] if y['family_size']==8)
        intervals.append(f"| {LABELS[r['candidate']]} / {LABELS[r['control']]} | {r['cost']} | {pp(x['cagr_spread'])} | [{pp(i['cagr_spread_lower'])}, {pp(i['cagr_spread_upper'])}] |")
    repaired=compare['old_failures_repaired']
    entitlements=[r['entitlement'] for r in repaired]
    actual_lots=sorted({(r['parent_quantity'],r['whole_child_quantity'],r['fractional_share_equivalent']) for r in entitlements})
    cases='；'.join(f'{q} 股 CTRA → {w} 股 DVN，零碎权益 {f:g} 股' for q,w,f in actual_lots)
    economic_gross_equal=sum(not set(r['changed_files']).intersection({'equity.csv','fills.jsonl','trades.csv','positions.csv','cash_account_journal.json'}) for r in compare['claim_comparisons'])
    paper=read(HERE/'paper_receipt.json')
    assert paper['pages']==43 and paper['http_status']==200
    for k in range(1,44):
        assert (HERE/f'runtime/paper_v1/p{k:02}.json').stat().st_size>0
    code_tests=sum(tests.values())
    body=f"""# 美股行业动量：原生多因子研究

**补齐 498 份 SEC 原始申报头并完成 24 个原生账户情景。两个预先冻结的行业动量组合均拒绝晋级。** M＋P 历史年化有所提高，但回撤加深、因子预测未过门槛；B＋P 年化与回撤均劣于原三因子。同批保留原始失败，当前没有独立样本外、模拟盘或实盘结果。

## 同合同账户

2023-04-03 至 2026-09-30；起始 USD10,000，42 个真实美股月末信号、下一交易日开盘；整股、Top10、实际持仓每次最多一次主动替换、原生结算／公司行动／期末清仓。标准佣金 30bp、最低 USD1、滑点 10bp；压力情景各项翻倍。表中为零估值口径、日历复利年化及含起始资本的最大回撤；原生 bench 年化另存。SPY 为同执行合同的单标的对照。

| 策略 | 标准净年化 | 最大回撤 | 双倍成本净年化 | 最大回撤 |
|---|---:|---:|---:|---:|
{chr(10).join(account_table)}

M 为 252–21 日动量，A 为动量加速度，F 为财报事件超额收益，P 为行业动量，B 为同资格池重算的既有 M＋A＋F。固定 2022 年锚定 495 只证券，加载 503 条行情含后继证券及 ETF；共同资格池每月 {screen['common_eligible_min']}–{screen['common_eligible_max']} 只，中位 {screen['common_eligible_median']:.0f} 只、共 {screen['common_eligible_cells']:,} 股票月。2025 年起为已知历史回放。该共用资格、起点、权重和成本约定限定了横向比较。

{chr(10).join(findings)}

## 数据与方法

- 用现有 SEC 请求限速和固定身份取得历史申报的原始头：498/498 精确核对归属、原始接受时钟和 SIC，映射 54 个两位 SIC 行业。按 2022-12-30 锚点固定；不把当代分类填回过去。报告股数乘同月末原始价格是市值代理，19,103 个名义收盘价与执行源交叉校验无缺失／不一致。公司身份、动态行业和历史数据版本仍有边界。
- [OpenSourceAP 固定提交](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/IndMom.py)实际复合前 1–5 月收益；本地按当月末代理市值加权，至少 5 个有效同业且覆盖组内 80%，保留未知。原[论文 Table I / II](https://spinup-000d1a-wp-offload-media.s3.amazonaws.com/faculty/wp-content/uploads/sites/3/2019/09/DoIndustriesExplainMomentum.pdf)用月度行业组合及历史 CRSP 分类，Table II Panel B 为六个月排序与持有的多空构造。本地固定 SEC SIC、Top10 多头现金账户是有边界的改写。保留原 PDF、43 页原生抽取回执和 Table I／II 方法页图。
- 本地扩展 SEC 头解析、行业输入和 Registry 因子，再通过原生 `factor_analysis`、SignalEngine、假设／配置／执行／关联／SQLite bench。独立复算仅用于检查输入、目标权重和账本。9 项序列 × 全段／前段／回放＝27 次原生诊断；原生五组曲线全部读取及存档。标签是相邻月末总收益；不把无成本分组诊断当作可交易收益。

| 全段诊断 | 平均秩 IC | IR | 正 IC 占比 |
|---|---:|---:|---:|
{chr(10).join(ic)}

P 和 M 的平均秩相关 {screen['raw_industry_momentum_mean_rank_correlation']:.3f}；P 的前段和回放 IC 均为负。两个组合也未达到预设预测门槛，未翻转方向、改权、删股或改窗口重测。

## 公司行动修复与原生复核

第一批 24 个情景有 20 个实际 bench，4 个纯行业账户因 CTRA 换股未建模而停止，保留失败和未知收益。根据 [SEC 完成交割 8-K](https://www.sec.gov/Archives/edgar/data/858470/000110465926057278/tm2613882d1_8k.htm)、[签署协议 §1.9](https://www.sec.gov/Archives/edgar/data/858470/000110465926008979/tm264761d1_ex2-1.htm) 和[发行人公告](https://www.globenewswire.com/news-release/2026/05/07/3290012/0/en/devon-energy-and-coterra-energy-complete-merger.html)，每股 CTRA 换 0.70 股 DVN；零碎部分由代理出售，真实净款和付款日未知。使用发行人公告 08:30 ET 加一小时；拒绝当日盘后的 SEC 完成接受时钟用于开盘。公司行动分账是项目本地原生扩展，整股交付为建模假设。

本批实际权益：{cases}。整股按原生路径处理；假如出现零碎权益，代理出售金额和付款未证实，gross 仅以当日开盘价作估值，zero 估零，两者都不进入购买力。合成测试覆盖有零碎权益时从换股、交割到期末清仓的账户。没有虚构经纪商到账、零碎成交或原生订单。

修复只替换 CTRA 一条公司行动。重新完成 24/24 实际 bench；原成功 20 个账户 × 6 类财务文件逐字节一致。12 对 gross/zero 中 {compare['claim_pairs_byte_equal']} 对六类文件全同，{economic_gross_equal} 对的净值、成交、交易、持仓和现金文件全同；具体元数据和差异见 `batch_comparison.json`。第二批独立对账复核了 {result['fills_checked']:,} 条模拟成交、{result['equity_rows_checked']:,} 条净值和 {result['target_cells_checked']:,} 个目标单元。四批针对性测试通过 {code_tests} 项，含 125 项执行回归；初次失败日志保留。

## 配对不确定性

42 个实际原生月净值增量，主 6 月循环区块、3/12 月敏感性、每项 100,000 次、固定种子。零估值为预定主口径，八项局部比较调整；gross 单列敏感性。这些区间只描述已观察路径，没有覆盖整个历史研究搜索，也不代表未来盈利概率。

| 候选 / 对照 | 成本 | 年化差（百分点） | 局部调整区间（百分点） |
|---|---|---:|---:|
{chr(10).join(intervals)}

## 可核查记录

- `results.json`：净值、公司行动、门槛和配对区间索引。
- `runtime/accounts_v2/verified.json`、同目录 `strategy_store.db`：24 个完成账户及真实 bench；`runtime/accounts_v1` 保留 20 个早期 bench 和 4 个失败。
- `header_verification.json`、`group_evaluation.json`、`runtime/inputs_v4/action_amendment.json`：数据和修复细节。
- `completion.json`：输入、代码、源码和运行证据的 SHA-256 封存。

两批共 56 个策略／因子记录全部禁用。未下单、未部署、未修改交易服务。港股财报因子的独立结果在 [港股年度盈利／投资研究](../hk_annual_quality_native_20261111_v1/README.md)。更高收益且更好回撤的长期目标仍未达到。
"""
    (HERE/'README.md').write_text(body)
    save(HERE/'results.json',dict(accounts=rows,earlier_failures=old_result['failures'],gates=gates,
         primary_uncertainty=primary,test_counts=tests,account_verification=result,lifecycle=lifecycle,
         economic_gross_zero_parity_pairs=economic_gross_equal,reference_paper=paper,
         shared_pool=dict(min=screen['common_eligible_min'],max=screen['common_eligible_max'],
                          median=screen['common_eligible_median'],stock_months=screen['common_eligible_cells']),
         broad_research_goal_complete=False,independent_oos=False,production_eligible=False))

    manifest=read(out/'batch_manifest.json')
    prepared=read(Path(manifest['prepared'])/'prepared.json')
    expected={**prepared['source_and_input_hashes'],**prepared['markets']['US']['input_hashes'],
              **manifest['source_hashes'],**uncertainty['source_hashes']}
    paths={Path(p) for p in expected}
    paths.update(p for p in HERE.rglob('*') if p.is_file() and p.name!='completion.json'
                 and p.suffix not in {'.pyc','.db-shm','.db-wal'} and 'matplotlib' not in p.parts)
    # Include earlier per-run completion receipts; the campaign seal excludes itself.
    paths.update(p for p in HERE.rglob('completion.json') if p!=HERE/'completion.json')
    for path,digest in headers['files'].items():
        assert path not in expected or expected[path]==digest
        expected[path]=digest
        paths.add(Path(path))
    index=seal(paths,expected)
    save(HERE/'completion.json',dict(status='completed_historical_research_candidates_rejected',
         sealed_utc=datetime.now(timezone.utc).isoformat(),files=len(index),file_index=index,tests=tests,
         native_attempts=48,native_benches=44,preserved_failed_attempts=4,final_native_benches=24,
         disabled_artifacts=56,candidates_rejected=2,source_drift=False,independent_oos=False,
         broader_goal_complete=False,production_eligible=False,orders_submitted=0,services_changed=0))
    assert read(HERE/'completion.json')['file_index'][str((HERE/'results.json').relative_to(ROOT))]['sha256']==sha(HERE/'results.json')
    print('SEALED',len(index),'files; 24 final benches; 2 candidate rejections')


if __name__=='__main__':
    main()
