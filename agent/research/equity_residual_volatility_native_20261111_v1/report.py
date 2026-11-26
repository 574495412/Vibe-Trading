"""Publish and seal the native cross-market residual-volatility study."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import sqlite3

from common import HERE, ROOT, read, save, sha

LABELS={'baseline':'既有基准','residual':'纯低残差波动','baseline_residual':'基准＋低残差波动',
        'baseline_total':'基准＋低总波动','benchmark':'ETF 对照'}
BATCHES=('hk_accounts_v1','us_accounts_v1','hk_accounts_v2','us_accounts_v2','us_residual_v3')


def pct(value):
    return f'{100*value:.2f}%'


def pp(value):
    return f'{100*value:+.2f}'


def lifecycle():
    output={}
    for batch in BATCHES:
        path=HERE/'runtime'/batch
        db_path=path/'strategy_store.db'
        wal=path/'strategy_store.db-wal'
        assert not wal.exists() or wal.stat().st_size==0
        with sqlite3.connect(db_path.as_uri()+'?immutable=1',uri=True) as db:
            bench=db.execute('select count(*) from bench_history').fetchone()[0]
            artifacts=db.execute('select count(*) from artifacts').fetchone()[0]
            assert db.execute("select count(*) from artifacts where status!='disabled'").fetchone()[0]==0
        hypotheses={h['hypothesis_id']:h['status'] for h in read(path/'hypotheses.json')}
        rows=read(path/'accounts.json')
        for row in rows:
            assert hypotheses[row['hypothesis_id']]==('rejected' if row['policy']=='baseline_residual' else 'exploring')
        output[batch]=dict(benches=bench,disabled=artifacts,attempts=len(rows),
                           hypotheses=dict(Counter(hypotheses.values())))
    assert sum(x['benches'] for x in output.values())==42
    assert sum(x['attempts'] for x in output.values())==46
    assert sum(x['hypotheses'].get('rejected',0) for x in output.values())==8
    return output


def seal(expected):
    files={Path(path) for path in expected}
    files.update(p for p in HERE.rglob('*') if p.is_file() and p!=HERE/'completion.json'
                 and p.suffix not in {'.pyc','.db-wal','.db-shm'} and 'matplotlib' not in p.parts)
    index={}
    cache={}
    for path in sorted(files):
        stat=path.stat()
        identity=(stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns)
        if identity not in cache:
            with path.open('rb') as stream:
                cache[identity]=hashlib.file_digest(stream,'sha256').hexdigest()
        value=cache[identity]
        assert str(path) not in expected or value==expected[str(path)],path
        index[str(path.relative_to(ROOT))]=dict(sha256=value,bytes=stat.st_size)
    return index


def main():
    results=read(HERE/'results.json')
    screen=read(HERE/'screen_summary.json')
    uncertainty=read(HERE/'uncertainty.json')
    protocol=read(HERE/'protocol.json')
    assert not any(g['joint_passed'] for g in results['gates'].values())
    cases={(r['market'],r['policy'],r['cost'],r['claim']):r for r in results['accounts']}
    assert len(cases)==40
    records=lifecycle()
    disabled=sum(x['disabled'] for x in records.values())
    test_count=int(re.search(r'(\d+) passed',(HERE/'tests_v4.log').read_text()).group(1))
    assert test_count==31
    table=[]
    for market in ('US','HK'):
        for policy,label in LABELS.items():
            a,b=(cases[market,policy,c,'zero'] for c in protocol['costs'])
            table.append(f"| {market} | {label} | {pct(a['calendar_cagr'])} / {pct(a['max_drawdown'])} | {pct(b['calendar_cagr'])} / {pct(b['max_drawdown'])} |")
    ic_table=[]
    for r in screen['receipts']:
        if r['split']=='all' and r['factor'] in ('raw_residual','raw_total','baseline','baseline_residual','baseline_total'):
            metrics=r['result']
            ic_table.append(f"| {r['market']} | {r['factor']} | {metrics['ic_mean']:+.5f} | {metrics['ir']:+.3f} | {pct(metrics['ic_positive_ratio'])} |")
    interval_table=[]
    for r in uncertainty['results']:
        if r['primary']:
            item=r['result']
            bounds=next(i for i in item['intervals'] if i['family_size']==12)
            interval_table.append(f"| {r['market']} | {r['cost']} | {LABELS[r['control']]} | {pp(item['cagr_spread'])} | [{pp(bounds['cagr_spread_lower'])}, {pp(bounds['cagr_spread_upper'])}] |")
    us_claim=[]
    for record in results['us_claim_sensitivity']:
        if record['cost']=='standard':
            key='US',record['policy'],'standard'
            a,b=(cases[*key,claim] for claim in ('gross','zero'))
            us_claim.append(f"| {LABELS[record['policy']]} | {pct(a['calendar_cagr'])} | {pct(b['calendar_cagr'])} | {pp(a['calendar_cagr']-b['calendar_cagr'])} |")
    hk=screen['markets']['HK']
    us=screen['markets']['US']
    assert sum(len(x['repaired_accounts']) for x in [results['dayforce_repair']])==4
    cash_repair=results['dayforce_repair']['repaired_accounts']
    shares=sorted({int(r['entitlement']['parent_quantity']) for r in cash_repair})
    assert shares==[12,13]
    srcs=read(HERE/'source_followup.json')
    assert srcs['international_working.pdf']['http']==srcs['youtube_oembed.json']['http']==200
    us_gross_equal=sum(not r['differences'] for r in results['claim_comparisons']['US'])
    hk_gross_equal=sum(not r['differences'] for r in results['claim_comparisons']['HK'])
    body=f"""# 港美股低残差波动多因子研究

美股加入低残差波动后，标准成本净年化由 **40.06% 降至 10.47%**，最大回撤由 22.75% 降至 16.97%。港股动量加入低残差波动后，净年化由 **8.71% 升至 10.96%**，最大回撤由 11.93% 加深至 15.42%，同口径总波动组合的收益和回撤均更好。两组新组合均未通过冻结的预测、经济及配对不确定性门槛。

## 同口径原生账户

美股 2023-04-03 至 2026-09-30，USD 10,000，固定历史 495 只股票，Top10 整股，佣金 30 bp、最低 USD 1、滑点 10 bp。港股 2021-01-04 至 2026-09-30，HKD 100,000，固定十股，Top3、80% 目标预算、整手、容量约束，综合费 50 bp、最低 HKD 15、滑点 10 bp。月末信号、下一实际交易日开盘，按实际持仓每次最多替换一只，使用原生结算与期末清仓。双倍成本将每项成本乘二。

美股基准是同批共同资格池重算的动量、加速度与 SEC 财报反应组合。港股基准是同池纯动量。表中为未确认款项零估值情景，净年化按实际日历日跨度计算，回撤含初始资本。ETF 对照分别为 SPY 和 2800.HK。

| 市场 | 策略 | 标准成本净年化 / 最大回撤 | 双倍成本净年化 / 最大回撤 |
|---|---|---:|---:|
{chr(10).join(table)}

## 回归与数据

- 美股按上一个完整月的日度个股总回报代理扣除 RF，回归截距、Mkt−RF、SMB 和 HML。港股用同月个股港元总回报代理对盈富基金港元收益做一因子回归。两者都用残差样本标准差取负。总波动对照用同一组因变量的样本标准差取负。每个市场使用本地完整交易日，至少 15 日。缺报价、非普通公司行动月份和奇异回归保留未知。
- 固定版本 OpenSourceAP 的 IdioVol3F 实现对每股每月用日度超额回报做 FF3 回归并取残差标准差。本地加入全交易日约束，并在决策月末用上一个完整月。日度 French 数据为 202609 CRSP 版本，历史分发时点及修订版本未获得认证。港股的一因子估计与国际论文的区域／全球 FF3 定义有区别。[固定 GitHub 实现](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/ZZ0_RealizedVol_IdioVol3F_ReturnSkew3F.py) · [原工作论文](https://www.nber.org/system/files/working_papers/w10852/w10852.pdf) · [国际工作论文](https://www.ruf.rice.edu/~yxing/AHXZ_011906.pdf) · [French 数据库](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html)
- 美股 42 次、港股 69 次月末决策。共同资格分别为每月 {us['common_min']}–{us['common_max']} 只、共 {us['common_stock_months']:,} 股票月，及每月 {hk['common_min']}–{hk['common_max']} 只、共 {hk['common_stock_months']:,} 股票月。用独立最小二乘复核 {us['ols_audit']['scalar_cells']+hk['ols_audit']['scalar_cells']:,} 个股票月，最大误差约 {max(us['ols_audit']['max_scalar_error'],hk['ols_audit']['max_scalar_error']):.2g}。改动未来收益及回归变量时，此前已形成的数值逐项一致。
- X 官方研究文章的索引介绍了情绪标准化、波动和来源分散度。本轮未获得可回放的历史帖子面板。YouTube 的公开元数据确认 Ben Felix 视频主题为低波动与低 Beta，字幕未取得。抖音公开检索文案把低波动、动量和反转列为价格特征，未获得视频全文。本轮的可复核公式来自论文和固定 GitHub 源码。[X 官方研究](https://blog.x.com/en/insights/twitter-data-and-the-financial-markets) · [YouTube](https://www.youtube.com/watch?v=xUbJ21WcUWA) · [抖音](https://jingxuan.douyin.com/m/video/7462249785119001895)

## 预测与配对结果

原生 Registry 计算后调用 `factor_analysis` 48 次，覆盖全段、前段和历史回放的 IC 及五组净值。标签为下一相邻月末行动感知收益，跨越回放切点的标签仅留在全段。股票月标签与账户调仓时点分别保存。美股低残差波动与低总波动平均秩相关 {us['rank_correlations']['residual_total']:.3f}，港股 {hk['rank_correlations']['residual_total']:.3f}。两边低残差波动组合的回放秩 IC 均为负。

| 市场 | 因子或组合 | 全段平均秩 IC | IR | 正 IC 占比 |
|---|---|---:|---:|---:|
{chr(10).join(ic_table)}

主检验使用零估值口径的 42／69 个实际原生月净收益，循环区块长度 6 个月、3 和 12 个月敏感性，每项 100,000 次。12 项局部比较调整，另对有不同净值的美股 gross 口径复算。区间描述已观察历史路径，完整历次策略搜索的选择调整仍缺失。

| 市场 | 成本 | 低残差组合对照 | 净年化差（百分点） | 调整后区间（百分点） |
|---|---|---|---:|---:|
{chr(10).join(interval_table)}

## 账户补数与估值敏感性

港交所确认 2023-09-01 和 2023-09-08 全天停市并暂停清算结算。原冻结结算日历包含这两日，本批据此修正因子日历和原生结算配置。原生 T+2 检查中，2023-08-31 的交割日由 09-04 改为 09-05，2023-09-07 的交割日由 09-11 改为 09-12。[台风停市公告](https://www.hkex.com.hk/News/Market-Communications/2023/2309012news?sc_lang=en) · [黑雨停市公告](https://www.hkex.com.hk/news/market-communications/2023/2309083news?sc_lang=en)

美股纯低残差波动的 4 个原生回测因 Dayforce 现金并购缺失而中止，保留 0 bench 和未知收益。Dayforce 8-K 及 NYSE 摘牌通知明确每股 USD 70，SEC 提交索引的接受时钟为 2026-02-04 09:23:34 ET。本批以该时钟入账，实际持有 12 或 13 股，对应 USD 840 或 910。款项到账日未知，原生现金权利在两种估值中都保留且不进入购买力。当日没有组合调仓。额外加一小时的情景无法在当日开盘入账，保留原生拒绝记录，未赋予该情景收益。[Dayforce 8-K](https://www.sec.gov/Archives/edgar/data/1725057/000114036126003628/ef20064744_8k.htm) · [SEC 索引](https://data.sec.gov/submissions/CIK0001725057.json) · [NYSE 通知](https://www.sec.gov/Archives/edgar/data/1725057/000087666126000087/ruleprovisionnotice.htm)

美股 10 对估值中 {us_gross_equal} 对财务文件逐字节一致。港股 10 对中 {hk_gross_equal} 对一致。美股仍有沿用旧估值处理的未到账并购款项。标准成本下，SEE 影响两组风险组合，纯低残差波动还涉及 ATVI、JNPR 和 HOLX。这些旧口径造成净值与后续仓位路径差异，详见实际公司行动和现金账本。

| 美股标准成本 | Gross 净年化 | Zero 净年化 | 差（百分点） |
|---|---:|---:|---:|
{chr(10).join(us_claim)}

## 可复核记录

主结果 40 个实际 SQLite bench，港股 20 个，美股原批成功 16 个及补数重跑 4 个。美股原批成功账户在 Dayforce 交割前没有持仓，行情、分数和费用输入逐项核对一致。另保留 4 个中止尝试及 2 个早期真实 bench。两个早期账户因审计入口漏传日期而停止编排，补齐日期后重复执行的财务文件逐字节一致。31 项针对性测试通过，所有 {disabled} 个隔离策略／因子记录均已禁用。原生工具回执、输出账本和哈希索引存于同目录。

- [机器结果](results.json)
- [配对区间](uncertainty.json)
- [公司行动补数](runtime/inputs_v5/dayforce_amendment.json)
- [冻结协议](protocol.json)
- [证据封存](completion.json)

本批两组组合均拒绝晋级。窗口为已观察历史，独立样本外验证仍待完成。
"""
    (HERE/'README.md').write_text(body)
    save(HERE/'lifecycle.json',records)
    expected={}
    for name in ('inputs_v4','inputs_v5'):
        file=HERE/'runtime'/name/'prepared.json'
        item=read(file)
        expected.update(item['source_and_input_hashes'])
        for market in item['markets'].values():
            expected.update(market['input_hashes'])
            expected[market['base_config']]=market['base_config_sha256']
            expected[market['bridge']]=market['bridge_sha256']
    for name in ('us_accounts_v2','hk_accounts_v2','us_residual_v3'):
        m=read(HERE/'runtime'/name/'batch_manifest.json')
        expected.update(m['source_hashes'])
    expected.update(results['batch_verification'])
    for name in ('source_followup.json','dayforce_sources.json','hk_closures.json'):
        for row in read(HERE/name).values():
            if row.get('path'):
                expected[row['path']]=row['sha256']
    prior_license=HERE.parent/'industry_peer_native_20261111_v1/runtime/references_v1/LICENSE.txt'
    assert 'GNU GENERAL PUBLIC LICENSE' in prior_license.read_text()
    expected[str(prior_license)]=sha(prior_license)
    owners=HERE/'runtime/owner_sources/final'
    owners.mkdir(exist_ok=True)
    for p in [ROOT/'agent/backtest/loaders/monthly_volatility_inputs.py',
              ROOT/'agent/src/factors/zoo/core/equity_residual_vol_monthly.py',
              ROOT/'agent/src/factors/zoo/core/equity_total_volatility_monthly.py',
              ROOT/'agent/tests/test_monthly_volatility_inputs.py',
              ROOT/'agent/tests/factors/test_core_registry.py']:
        (owners/p.name).write_bytes(p.read_bytes())
    files=seal(expected)
    save(HERE/'completion.json',dict(status='historical_research_complete_two_candidates_rejected',
        sealed_utc=datetime.now(timezone.utc).isoformat(),files=len(files),file_index=files,
        actual_benches=42,primary_benches=40,attempts=46,failed_attempts=4,
        factor_diagnostics=48,tests_passed=test_count,disabled_artifacts=disabled,
        historical_search_adjustment_complete=False,independent_oos=False,broader_goal_complete=False,
        production_eligible=False,orders_submitted=0,services_changed=0))
    print('SEALED',len(files),'files;',disabled,'disabled artifacts; 40 primary benches')


if __name__=='__main__':
    main()
