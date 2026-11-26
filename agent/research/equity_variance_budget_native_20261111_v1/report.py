"""Publish checked native results and a content-addressed evidence manifest."""
from collections import Counter
from datetime import datetime,timezone
import hashlib
from pathlib import Path
import sqlite3

from common import HERE,ROOT,read,save,sha
from evaluate import BATCHES,KEY

COHORTS={'US_early':'美股 2021–2022','US_recent':'美股 2023–2026','HK':'港股 2021–2026'}
POLICIES={'full':'原仓位','constant':'事前固定减仓','adaptive':'动态减仓'}


def pc(value):
    return f'{100*value:.2f}%'


def pp(value):
    return f'{100*value:+.2f}'


def lifecycle():
    result={}
    for name in BATCHES:
        out=HERE/'runtime'/name
        path=out/'strategy_store.db'
        wal=path.with_name(path.name+'-wal')
        assert not wal.exists() or wal.stat().st_size==0
        with sqlite3.connect(path.as_uri()+'?immutable=1',uri=True) as db:
            benches=db.execute('select count(*) from bench_history').fetchone()[0]
            total=db.execute('select count(*) from artifacts').fetchone()[0]
            assert db.execute("select count(*) from artifacts where status!='disabled'").fetchone()[0]==0
        verified=read(out/'verified.json')
        assert benches==verified['actual_benches']
        counts=dict(Counter(row['status'] for row in read(out/'hypotheses.json')))
        assert sum(counts.values())==verified['attempts']
        result[name]=dict(benches=benches,disabled_artifacts=total,hypothesis_status=counts)
    assert sum(x['benches'] for x in result.values())==39
    assert sum(x['hypothesis_status'].get('rejected',0) for x in result.values())==8
    return result


def hash_manifest(expected):
    files={Path(file) for file in expected}
    files.update(p for p in HERE.rglob('*') if p.is_file() and p!=HERE/'completion.json'
                 and p.suffix not in {'.pyc','.db-wal','.db-shm'}
                 and 'matplotlib' not in p.parts and '.git' not in p.parts)
    cache={}
    data={}
    for p in sorted(files):
        st=p.stat()
        key=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)
        if key not in cache:
            with p.open('rb') as handle:
                cache[key]=hashlib.file_digest(handle,'sha256').hexdigest()
        digest=cache[key]
        assert str(p) not in expected or expected[str(p)]==digest,p
        data[str(p.relative_to(ROOT))]=dict(sha256=digest,bytes=st.st_size)
    return data


def main():
    r=read(HERE/'results.json')
    protocol=read(HERE/'protocol.json')
    assert r['actual_benches']==39 and r['primary_accounts']==36
    assert r['gates']['US_early']['economic'] and not any(v['passed'] for v in r['gates'].values())
    assert '23 passed' in (HERE/'tests.log').read_text()
    cases={KEY(a):a for a in r['accounts']}
    account_table=[]
    budget_table=[]
    for c,label in COHORTS.items():
        review=read(HERE/'runtime'/f'inputs_{c}'/'variance_verification.json')
        budget_table.append(f"| {label} | {pc(review['constant'])} | {pc(review['mean_adaptive'])} | {review['adaptive_months_below_full']} / {protocol['cohorts'][c]['decisions']} |")
        for policy,name in POLICIES.items():
            a,b=(cases[c,policy,cost,'zero'] for cost in ('standard','stress'))
            account_table.append(f"| {label} | {name} | {pc(a['calendar_cagr'])} / {pc(a['max_drawdown'])} | {pc(b['calendar_cagr'])} / {pc(b['max_drawdown'])} |")
    diagnostic_table=[]
    for entry in r['matched_diagnostics']:
        c=entry['cohort']
        row=entry['row']
        d=cases[c,'adaptive','standard','zero']
        diagnostic_table.append(
            f"| {COHORTS[c]} | {pc(row['calendar_cagr'])} / {pc(row['max_drawdown'])} | {pc(d['calendar_cagr'])} / {pc(d['max_drawdown'])} | {pc(row['average_gross_exposure'])} / {pc(d['average_gross_exposure'])} |")
    interval_table=[]
    for item in r['uncertainty']:
        if not item['primary']:
            continue
        result=item['result']
        bounds=next(v for v in result['intervals'] if v['family_size']==12)
        interval_table.append(
            f"| {COHORTS[item['cohort']]} | {item['cost']} | {POLICIES[item['control']]} | {pp(result['cagr_spread'])} | [{pp(bounds['cagr_spread_lower'])}, {pp(bounds['cagr_spread_upper'])}] |")
    sources=read(HERE/'sources.json')
    slides=read(HERE/'presentation.json')
    assert all(sources[k]['http']==200 for k in ('moreira_muir_pdf','cederburg_pdf','multifactor_pdf'))
    assert slides['slides.pdf']['http']==slides['youtube_oembed.json']['http']==200
    commit=sources['github']['commit']
    assert len(commit)==40 and not sources['github']['executed']
    retired=lifecycle()
    disabled=sum(v['disabled_artifacts'] for v in retired.values())
    early_full=cases['US_early','full','standard','zero']
    early=cases['US_early','adaptive','standard','zero']
    info=f"""# 港美股多因子组合的动态波动率仓位

美股 2021–2022 年，动态减仓的净年化从 25.37% 提高到 26.39%，最大回撤从 21.51% 减至 16.34%。双倍成本下两项也改善。美股 2023–2026 年和港股长窗口出现收益下降、回撤改善的取舍。三组都未通过联合门槛，早期美股保留为历史研究候选。

## 原生账户比较

美股沿用动量、加速度与 SEC 财报反应三因子及 Top10 整股规则，早期窗口 2021-01-04 至 2022-12-30，后期 2023-04-03 至 2026-09-30。两组各 USD 10,000。港股沿用动量与个股总波动组合，固定十股池、Top3、80%原目标，2021-01-04 至 2026-09-30，HKD 100,000。以真实月末收盘决策，下一实际市场开盘执行，最多一次主动替换。保留先前费用、整手、容量、应收、结算和期末清仓合同。

| 市场与窗口 | 规则 | 标准成本净年化 / 最大回撤 | 双倍成本净年化 / 最大回撤 |
|---|---|---:|---:|
{chr(10).join(account_table)}

12 个原仓位对照各 7 类财务及目标文件都与上一轮逐字节一致。每个配置沿用原选股分数与换仓规则。目标预算变化可能改变实际持仓，进而影响以后日期的保留名单。各组合实际敞口和入选差异见机器结果。各市场和成本下 gross 与 zero 的主账户净值路径一致。

## 仓位规则和因果校验

按 SPY 或 2800.HK 当月完整日收益计算样本方差。以此前 12 个完整月的方差中位数除以当月方差，先限制在 1 以内，再与 1 等权混合。低波动时可恢复原目标，高波动时保留至少原预算的 50%。股票得分及每次选中股票的等分方式沿用原规则。美国市场基准使用已封存总回报代理，港股使用已封存港元现金再投资代理及港交所确认的两日停市校正。只在下一交易日开盘使用已经完成的当月数据。

固定减仓对照取评价窗口之前 12 个月自适应比例的平均值。未使用当年后续收益拟合仓位。逐月独立方差与中位数复核，实际因子输入误差上限 2.23e-16。对未来数据做扰动不改变历史已形成的仓位比例。

| 窗口 | 事前固定比例 | 动态实际目标比例均值 | 动态低于原目标的月份 |
|---|---:|---:|---:|
{chr(10).join(budget_table)}

窗口内动态平均目标普遍高于事前固定对照。因此另做三次标准成本、零估值的描述性原生回测，把固定目标设为动态规则在整个评价窗口的目标均值。该比例使用了窗口内未来信息，只用于归因。实际敞口仍可受成交和现金影响。

| 窗口 | 平均目标匹配固定对照净年化 / 回撤 | 动态净年化 / 回撤 | 实际股票敞口，固定 / 动态 |
|---|---:|---:|---:|
{chr(10).join(diagnostic_table)}

早期美股的两条归因路径实际股票敞口只差约 0.16 个百分点，动态的净年化高出约 5.22 个百分点。相对原仓位，2021 年两者净收益接近，2022 年动态净收益 {pc(early['segments']['replay']['total_return'])}，原仓位 {pc(early_full['segments']['replay']['total_return'])}。该早期样本按后来的固定股票池回放，包含存续和构成条件。

## 配对不确定性

用 24、42、69 个实际原生月净收益做配对循环分块重采样。6 月主区块，3 和 12 月敏感性，每项 100,000 次，12 项局部比较调整。此区间描述既有路径的统计不确定性。历史研究搜索和市场结构变化不由这些区间消除。

| 窗口 | 成本 | 动态相对对照 | 净年化差（百分点） | 调整区间（百分点） |
|---|---|---|---:|---:|
{chr(10).join(interval_table)}

## 外部研究

Moreira 与 Muir 的论文对当月已实现方差取倒数来调整下一月风险，且另做无杠杆限制。本地使用市场 ETF 方差替代组合自身方差，以历史中位数作事前归一化，半幅调整并落到现金账户。Cederburg 等对 103 个股票策略的研究区分了事后回归超额与可执行的前向配置。DeMiguel 等讨论多因子条件风险配置，本文只检验既有分数上的市场仓位调节。[Moreira 与 Muir](https://amoreira2.github.io/alan-moreira.github.io/VolPortfolios_published.pdf) · [Cederburg 等](https://www.lehigh.edu/~xuy219/research/COWY.pdf) · [DeMiguel 等](https://doi.org/10.1111/jofi.13395)

固定 GitHub 实现在月频分支先计算月内平方离差和，对方差滞后一期，再用全样本波动匹配系数归一化。本地只阅读源码，归一化完全使用过去月份。YouTube NBER 演讲从作者页面定位，官方元数据已取得，已阅读相关作者幻灯片，视频字幕没有取得。X 和抖音公开搜索未取得可核验的同主题原始技术正文。[固定 GitHub 源码](https://github.com/kkg98/volatility-managed-portfolios/blob/{commit}/volatility_managed_portfolios.R) · [NBER 演讲](https://www.youtube.com/watch?v=2u7WsWPUqck) · [作者幻灯片](https://amoreira2.github.io/alan-moreira.github.io/SlidesVol.pdf)

## 封存

36 个主账户和 3 个归因账户全部写入原生 SQLite bench。独立审计覆盖目标、费用、成交、已结算现金和逐日净值。23 项相关测试通过，{disabled} 个隔离研究注册均已禁用。选股因子的 Registry 与历史 factor_analysis 证据继续引用原有批次，本批增加组合总仓位规则。早期结果需要独立前向验证。

[机器结果](results.json) · [冻结协议](protocol.json) · [资料索引](sources.json) · [证据哈希](completion.json)
"""
    (HERE/'README.md').write_text(info)
    save(HERE/'lifecycle.json',retired)
    expected={}
    for name in BATCHES:
        out=HERE/'runtime'/name
        manifest=read(out/'batch_manifest.json')
        p=Path(manifest['prepared'])/'prepared.json'
        expected[str(p)]=manifest['prepared_sha256']
        prep=read(p)
        expected.update(prep['source_and_input_hashes'])
        for item in prep['markets'].values():
            expected.update(item['input_hashes'])
            expected[item['bridge']]=item['bridge_sha256']
            expected[item['base_config']]=item['base_config_sha256']
        for path,digest in manifest['source_hashes'].items():
            expected[str(out/'owner_sources'/Path(path).relative_to(ROOT))]=digest
    for row in [*sources.values(),*slides.values(),*sources['github']['files'].values()]:
        if row.get('path'):
            expected[row['path']]=row['sha256']
    files=hash_manifest(expected)
    save(HERE/'completion.json',dict(status='historical_volatility_budget_research_complete',sealed_at=datetime.now(timezone.utc).isoformat(),
        files=len(files),file_index=files,actual_benches=39,primary_benches=36,matched_diagnostics=3,
        untouched_full_controls=12,tests_passed=23,disabled_artifacts=disabled,independent_oos=False,
        broader_goal_complete=False,production_eligible=False,orders_submitted=0,services_changed=0))
    print('SEALED',len(files),'paths; 39 benches',flush=True)


if __name__=='__main__':
    main()
