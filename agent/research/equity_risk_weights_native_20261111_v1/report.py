"""Seal native allocation and merger accounting evidence."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import sqlite3
import subprocess

from common import HERE, ROOT, read, save, sha
from evaluate import BATCHES, KEY


def pc(value):
    return f'{100*value:.2f}%'


def pp(value):
    return f'{100*value:+.2f}'


def status():
    result={}
    for batch in BATCHES:
        path=HERE/'runtime'/batch
        file=path/'strategy_store.db'
        wal=file.with_name(file.name+'-wal')
        assert not wal.exists() or wal.stat().st_size==0
        with sqlite3.connect(file.as_uri()+'?immutable=1',uri=True) as db:
            benches=db.execute('select count(*) from bench_history').fetchone()[0]
            artifacts=db.execute('select count(*) from artifacts').fetchone()[0]
            assert db.execute("select count(*) from artifacts where status!='disabled'").fetchone()[0]==0
        rows=read(path/'hypotheses.json')
        result[batch]=dict(benches=benches,artifacts=artifacts,hypotheses=dict(Counter(r['status'] for r in rows)))
    assert sum(r['benches'] for r in result.values())==29
    assert sum(r['hypotheses'].get('rejected',0) for r in result.values())==8
    return result


def index_files(expected):
    paths={Path(path) for path in expected}
    for path in HERE.rglob('*'):
        if (path.is_file() and path!=HERE/'completion.json'
                and path.suffix not in ('.pyc','.db-wal','.db-shm')
                and '.git' not in path.parts and 'matplotlib' not in path.parts):
            paths.add(path)
    cache={}
    index={}
    for path in sorted(paths):
        s=path.stat()
        key=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
        if key not in cache:
            with path.open('rb') as stream:
                cache[key]=hashlib.file_digest(stream,'sha256').hexdigest()
        digest=cache[key]
        assert str(path) not in expected or expected[str(path)]==digest,path
        index[str(path.relative_to(ROOT))]=dict(sha256=digest,bytes=s.st_size)
    return index


def main():
    results=read(HERE/'results.json')
    protocol=read(HERE/'protocol.json')
    assert not any(r['passed'] for r in results['gates'].values())
    accounts={KEY(r):r for r in results['allocation_accounts']}
    labels={'baseline':'等权基准','inverse_risk':'等权与逆波动各半'}
    returns=[]
    for market in ('US','HK'):
        for policy,label in labels.items():
            a,b=(accounts[market,policy,cost,'zero'] for cost in protocol['costs'])
            returns.append(f"| {market} | {label} | {pc(a['calendar_cagr'])} / {pc(a['max_drawdown'])} | {pc(b['calendar_cagr'])} / {pc(b['max_drawdown'])} |")
    cis=[]
    for row in results['uncertainty']:
        if not row['primary']:
            continue
        r=row['result']
        interval=next(i for i in r['intervals'] if i['family_size']==4)
        cis.append(f"| {row['market']} | {row['cost']} | {pp(r['cagr_spread'])} | [{pp(interval['cagr_spread_lower'])}, {pp(interval['cagr_spread_upper'])}] |")
    repairs=[]
    for row in results['accounting_comparisons']:
        if row['key'].endswith('standard_zero'):
            label=row['key'].removeprefix('US_monthly_').removesuffix('_standard_zero')
            repairs.append(f"| {label} | {pc(row['old_cagr'])} | {pc(row['corrected_cagr'])} | {pc(row['old_drawdown'])} → {pc(row['corrected_drawdown'])} |")
    assert all(r['selection_difference_dates']==0 for r in results['allocation_comparisons'])
    gross_parity=sum(not set(r['parity']['differences']).intersection({'equity.csv','fills.jsonl'})
                     for r in results['accounting_comparisons'] if r['key'].endswith('gross'))
    assert gross_parity==6
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=HERE/'runtime/riskfolio_git',text=True).strip()
    assert commit=='344b899eb72e5636330647f08e3c5d88a8f71a84'
    source_dir=HERE/'runtime/risk_sources'
    text=(source_dir/'riskfolio_hc_verified.py.txt').read_text()
    assert all(word in text for word in ('def _naive_risk', '1 / np.power(inv_risk, 2)', '1 / inv_risk'))
    sources=read(HERE/'source_followup.json')
    assert sources['mit_transcript.pdf']['http']==200
    assert '63 passed' in (HERE/'tests.log').read_text()
    lifecycle=status()
    disabled=sum(r['artifacts'] for r in lifecycle.values())
    section=f"""# 港美股个股风险权重与并购款复核

本批完成 16 个配置对照账户、12 个并购账务复跑和 1 个 Hologic 或有权益上限情景。美股风险加权略降回撤，年化低于原三因子等权。港股标准成本下年化提高，回撤小幅加深。两市场均未通过预先冻结的联合门槛。

## 同合同配置结果

美股为 2023-04-03 至 2026-09-30 的 USD 10,000 账户，固定历史 495 股、Top10。港股为 2021-01-04 至 2026-09-30 的 HKD 100,000 账户，固定十股、Top3、80%目标仓位。月末信号、下一交易日开盘，沿用原生整股／整手、真实持仓换仓、结算及期末清仓。标准佣金或综合费、最低费用和滑点沿用上一轮，双倍情景分别翻倍。

每次先用既有分数和实际持仓选股，再将一半目标预算等分、一半按上一个完整月的个股日收益波动率倒数分配。美股分数仍为原动量、加速度和 SEC 财报反应三因子。港股分数仍为动量。两组账户的每个调仓日入选股票集合均一致，风险加权只改目标权重。美股加权目标的最高单股权重 17.61%，港股 36.17%。8 个等权对照的 7 类财务和目标文件与上一轮逐字节一致。两种应收估值在本批配置账户中的净值路径逐字节一致。

| 市场 | 策略 | 标准成本净年化 / 最大回撤 | 双倍成本净年化 / 最大回撤 |
|---|---|---:|---:|
{chr(10).join(returns)}

配对检验用各自市场 42 和 69 个原生月净收益，主区块 6 个月，敏感性 3 和 12 个月，每项 100,000 次，四项局部比较调整。港股标准成本的年化增益区间高于零，但最大回撤加深约 0.08 个百分点。双倍成本下港股的收益和回撤均改善，年化增益区间跨零。这些窗口已经观察，完整研究搜索的选择调整与独立样本外验证仍缺失。

| 市场 | 成本 | 相对等权的净年化差（百分点） | 调整后区间（百分点） |
|---|---|---:|---:|
{chr(10).join(cis)}

## 来源及边界

项目复用上轮 Registry 的月度总波动特征和 48 次原生诊断，共同入选资格覆盖美股 20,381、港股 666 个股票月。本批没有重新拟合选股分数。风险数据由显式前一决策日与执行日映射连接，选中股票风险缺失时停止。独立 Decimal 实现逐行复核目标。应用原生 SignalEngine 计算，实际成交和收益来自原生现金账户。

风险贡献论文包含相同相关系数下的逆波动特例，也展示了异质相关性的影响。Riskfolio-Lib 固定提交的 `_naive_risk` 分支中，`vol` 使用逆标准差，`MV` 使用逆方差。本地固定折半配置只用个股波动率，未估计协方差。MIT OpenCourseWare 的 YouTube 配套逐字稿解释了两资产风险贡献示例和杠杆影响，本批保持原生现金账户。[论文](https://www.thierry-roncalli.com/download/erc.pdf) · [固定 GitHub 源码](https://github.com/dcajasn/Riskfolio-Lib/blob/{commit}/riskfolio/src/HCPortfolio.py#L190) · [MIT 逐字稿](https://ocw.mit.edu/courses/18-s096-topics-in-mathematics-with-applications-in-finance-fall-2013/2aa2fec3d040b7d3746ca7ba5c192041_8TJQhQ2GZ0Y.pdf)

X 原帖链接从公开归档找到，直读未返回正文。抖音公开说明涉及跨资产风险平价，未提供可复现权重或视频全文。配置规则来自论文、固定源码和冻结的本地权重设计。[X 原帖](https://x.com/nntaleb/status/1265282616481251331) · [公开归档](https://nassimtaleb.org/2020/05/symposium-risk-parity/) · [抖音说明](https://jingxuan.douyin.com/m/video/7592553471644077363)

## 美股并购款复核

ATVI、JNPR、SEE 的每股固定对价分别为 95、40、42.15 美元，HOLX 为 76 美元加每股一项非交易型或有权利。四条完成申报的 SEC 接受时钟均在相应交易日开盘前，采用原始时钟入账。这些日期均无组合调仓，另加一小时的时钟晚于开盘，该时钟变体仍待解决。四项固定本金计入原生净值并保留为不可用于买入的应收款。没有经纪商实际到账日期。[ATVI](https://www.sec.gov/Archives/edgar/data/718877/000110465923108985/tm2328253d1_8k.htm) · [JNPR](https://www.sec.gov/Archives/edgar/data/1043604/000119312525154400/d912160d8k.htm) · [SEE](https://www.sec.gov/Archives/edgar/data/1012100/000119312526148959/d86788d8k.htm) · [HOLX 签署协议](https://www.sec.gov/Archives/edgar/data/859737/000119312526144632/d135035dex101.htm)

HOLX 主情景把或有权利估为零。上限情景 12 项权利按每项 3 美元计 36 美元，锁定的固定本金为 912 美元。此情景较主情景净年化变动 {pp(results['ceiling']['change_cagr'])} 个百分点，实际可兑付金额仍未知。

| 美股原策略，标准成本零估值 | 原净年化 | 修正后净年化 | 最大回撤变化 |
|---|---:|---:|---:|
{chr(10).join(repairs)}

6 个毛额情景的净值和成交保持逐字节一致，固定本金原本已经反映在毛额情景中。纯低残差波动的剩余小差异与既有未到账款及后续仓位路径有关。上述修正是历史账务证据，选股与费用保留原定义。

## 核验

实际 SQLite bench 29 条。首次磁盘空间不足留下一个未完成尝试，保留原记录且没有收益证据。账务批另有一条 bench 已完成但审计文件写入中断，直接从原始产物重建独立审计。仅重跑缺失情景，所有 29 条主记录逐项读回。63 项针对性测试通过，{disabled} 个隔离注册全部禁用，未变更运行账户。

[完整结果](results.json) · [并购资料及配置差异](runtime/inputs_corrected/amendment.json) · [冻结协议](protocol.json) · [封存哈希](completion.json)
"""
    (HERE/'README.md').write_text(section)
    save(HERE/'lifecycle.json',lifecycle)
    expected={}
    for rev in ('inputs_base','inputs_corrected'):
        p=read(HERE/'runtime'/rev/'prepared.json')
        expected.update(p['source_and_input_hashes'])
        for market in p['markets'].values():
            expected.update(market['input_hashes'])
            for field in ('bridge','base_config'):
                expected[market[field]]=market[field+'_sha256']
    for row in sources.values():
        if row.get('path'):
            expected[row['path']]=row['sha256']
    for b in BATCHES:
        out=HERE/'runtime'/b
        for path,digest in read(out/'batch_manifest.json')['source_hashes'].items():
            archived=out/'owner_sources'/Path(path).relative_to(ROOT)
            expected[str(archived)]=digest
    index=index_files(expected)
    save(HERE/'completion.json',dict(status='historical_allocation_and_accounting_study_complete',
        sealed_at=datetime.now(timezone.utc).isoformat(),files=len(index),file_index=index,
        actual_benches=29,attempts=30,unresolved_attempts=1,tests_passed=63,disabled_artifacts=disabled,
        candidate_markets_passed=0,independent_oos=False,broader_goal_complete=False,
        production_eligible=False,orders_submitted=0,services_changed=0))
    print('SEALED',len(index),'files, 29 verified benches,',disabled,'disabled artifacts')


if __name__=='__main__':
    main()
