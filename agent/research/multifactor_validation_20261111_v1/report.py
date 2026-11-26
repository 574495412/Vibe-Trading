"""Publish fair controls and uncertainty, preserving the favorable historical NAV."""
from pathlib import Path
import sqlite3
from common import HERE,ROOT,read,save,sha


def main():
    result=read(HERE/'results.json');uncertainty=read(HERE/'uncertainty.json');hk=read(HERE/'hkex_probe.json')
    trials=read(HERE/'runtime/trial_inventory.json');batch=HERE/'runtime/accounts_v1'
    assert len(result['accounts'])==12 and len(result['old_account_parity'])==12
    assert len(uncertainty['results'])==24 and uncertainty['primary_family_gate'] is False
    for p,s in uncertainty['source_and_owner_hashes'].items():assert sha(p)==s,p
    with sqlite3.connect((batch/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        benches=db.execute('select count(*) from bench_history').fetchone()[0]
        active=db.execute('select count(*) from artifacts where disabled_at is null').fetchone()[0]
        assert benches==12 and active==0
    assert len(read(batch/'evaluation_receipts.json'))==12
    ref=read(HERE.parent/'acceleration_filing_revalidation_20261111_v1/results.json')
    performance=['| 方案 | 标准净年化 | 压力净年化 | 标准最大回撤 | 压力最大回撤 |','|---|---:|---:|---:|---:|']
    for name,policy,owner in [('三因子参考','combined',ref),('SPY','benchmark',ref),('QQQ','QQQ',result),('MTUM','MTUM',result),('QUAL/MTUM各半','QUAL_MTUM',result)]:
        standard=next(r for r in owner['accounts'] if r['policy']==policy and r['cost']=='standard' and r['claim']=='zero')
        stress=next(r for r in owner['accounts'] if r['policy']==policy and r['cost']=='stress' and r['claim']=='zero')
        performance.append(f"| {name} | {standard['calendar_cagr']:.2%} | {stress['calendar_cagr']:.2%} | {-standard['max_drawdown']:.2%} | {-stress['max_drawdown']:.2%} |")
    intervals=['| 成本 | 对照 | 三因子年化增量（百分点） | 校正区间下限（百分点） | 上限（百分点） |','|---|---|---:|---:|---:|']
    for row in uncertainty['results']:
        if not row['primary']:continue
        value=next(v for v in row['result']['intervals'] if v['family_size']==8)
        intervals.append(f"| {'标准' if row['cost']=='standard' else '压力'} | {row['benchmark']} | {row['result']['cagr_spread']*100:+.2f} | {value['cagr_spread_lower']*100:+.2f} | {value['cagr_spread_upper']*100:+.2f} |")
    text=f'''# 强 ETF 对照与收益不确定性验证

**三因子参考的40.08%／37.72%历史净年化仍成立，但本轮不能确认它对强基准有稳健超额。** 六个月配对分块的本批八项校正区间多数跨零；相对QQQ，标准成本年化差约12.79个百分点，区间约−6.85至＋37.36个百分点。保留较强历史参考，继续研究，不获得paper/live准入，港美股总目标仍未完成。

本批完成12个新的原生ETF账户、24组配对统计，以及港交所披露入口的一个具体样本。没有下单、部署、改动既有模拟账户、服务或发布开关。

## 同合同账户对照

2023-04-03至2026-09-30，初始USD10,000，42个原始月末决策、次日开盘、整股、结算现金、期末清仓。标准佣金30bp／最低$1、滑点10bp，压力各项加倍；沿用冻结股息、付款及税模型边界。三因子股票池与ETF资产集合不同，财务合同及评估窗口一致，不能外推为全市场动态股票池已认证。

{chr(10).join(performance)}

三因子年化较高，其最大日收盘回撤也高于三类新增ETF参考；不能只报告收益一列。这些均为已观察历史的建模账户，不是实际经纪收益。

QQQ、MTUM、QUAL/MTUM各半共12个成本／应收情景，通过 hypothesis→配置→SignalEngine→backtest→链接→SQLite bench。所有12项实际会计列与既有原生ETF归档一致。准备时仅将旧ETF省略的杠杆按GlobalEquityEngine有效默认1倍归一，未因收益改合同。

## 配对统计结果

输入为实际原生NAV的42个非重叠月度净收益，首月包含初始交易成本，最后一月包含清仓。候选和基准按相同循环块联合重采样；六个月为主块，三／十二个月为敏感性，每组100万次、固定种子20261111。

下表为主六个月块、95%名义区间、按本批八项比较调整尾部分位后的近似区间。数值单位是**候选减基准的年化收益差百分点**，不是候选收益区间或未来损失界限。

{chr(10).join(intervals)}

只有标准成本对SPY的本批主区间下限为正，压力对SPY及对强ETF的区间均跨零；预声明的八项共同准入未通过。即使不加八项调整，相对QQQ的普通95%区间也仍跨零。不能把重采样中正增量的比例叫成未来盈利概率。

三／十二个月块与80／800项尾部敏感性全部保留在[统计结果](uncertainty.json)，没有挑有利块长或改变候选。新接口为本地原生 `backtest.validation.paired_block_bootstrap`，调用已完成账户输出；它不撮合、不创建另一个账户，也不提供新的样本外证据。100项相关测试通过，既有验证默认方法未被替换。

## 搜索选择偏差仍未消除

只读盘点了{len(trials['stores'])}个浅层研究策略库，找到{trials['us_strategy_records']}条美股策略记录及{trials['distinct_current_engine_source_bytes']}种当前源码字节。它们包含相关情景、重复模型、不同窗口与版本，既不是独立试验数，也不是完整搜索台账。有效试验数仍未知，80／800是预声明的敏感性数值，不是由这份盘点估出的真实试验数。

因此本批八项尾部调整不能宣称覆盖整个研发历史的选择偏差。有限42个月、局部平稳性假设和先前挑选历史赢家的过程均限制推断；区间跨零表示证据不足，不能据此断言真实超额必然为零。

## 港股披露数据进展

官方公开HTTP会话已精确识别00700腾讯，并取得2026年3月完整查询页：10条页扩至11条，前缀一致、NEWS_ID唯一、hasNextRow=false、recordCnt=11；各记录都有分钟级发布时间。年度业绩公告记录为2026-03-18 16:30香港时间，已显式转换UTC。

这只证明一只股票一个月的元数据合同可观察。十股全历史、身份沿革、取消／重发时钟、价格窗口及原生港股事件因子尚未完成，`native_hk_event_factor_ready=false`；没有将美股SEC时间或美元面板代替港股数据。

正常读取公开表单和JSON，未执行远程GitHub代码、未启动其服务、未使用UA／代理轮换或挑战处理。参考GitHub固定提交、MIT来源、官方JavaScript和原始响应字节均保存在ignored runtime，摘要见[港股探查](hkex_probe.json)。

## 验收与复现

12／12实际原生bench，独立核对{result['verification']['equity_rows']:,}行净值、{result['verification']['fills']:,}笔成交、{result['verification']['target_cells']:,}个目标单元。最大NAV／现金误差为{result['verification']['maximum_nav_error']:.3g}／{result['verification']['maximum_cash_error']:.3g}美元。12项研究策略均disabled；较强历史参考本身没有改权重或被覆盖。

方法与来源见[来源研究](source_study.md)；[冻结协议](protocol.json)、[账户结果](results.json)、[统计结果](uncertainty.json)、[封存](completion.json)。原始输入、源码归档、公开网页和逐账户回执留在本地ignored runtime，散列清单给出确切路径。

已有目录不可覆盖；复现须用隔离目录及相同封存字节。流程为prepare.py、run_native.py（`--prepared inputs_v3 --batch accounts_v1`）、verify.py、uncertainty.py、inventory_trials.py、probe_hkex.py、capture_method_sources.py、report.py。网络来源变化应报告，不覆盖旧文件伪造相同版本。
'''
    (HERE/'README.md').write_text(text)
    files=[*HERE.glob('*.py'),*[HERE/n for n in ['protocol.json','prepared_summary.json','results.json','uncertainty.json','hkex_probe.json','source_study.md','README.md']],
           ROOT/'agent/backtest/validation.py',ROOT/'agent/backtest/paired_validation.py',ROOT/'agent/tests/test_paired_validation.py']
    save(HERE/'completion.json',{'native_benchmark_accounts':12,'actual_sqlite_bench':benches,'prior_benchmark_parity':12,'tests_passed':100,
        'paired_statistics':24,'bootstrap_draws_each':1000000,'primary_uncertainty_gate':False,'complete_historical_search_corrected':False,
        'hkex_metadata_sample_records':hk.get('records'),'hkex_full_history_ready':False,'native_hk_event_factor_ready':False,
        'verification':result['verification'],'files':{str(p):sha(p) for p in files},'broader_goal_complete':False,'orders_submitted':0,'services_changed':0})
    print('REPORT_SEALED',len(files),'files; uncertainty gate remains false',flush=True)


if __name__=='__main__':main()
