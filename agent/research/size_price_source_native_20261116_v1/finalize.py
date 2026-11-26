"""Recompute actual summaries,read SQLite and report frozen source rejections."""
from contextlib import closing
from math import fsum,sqrt
from pathlib import Path
import sqlite3,json
from common import HERE,ROOT,read,save,sha,panel


def main():
    assert not(HERE/'results.json').exists()
    p=read(HERE/'research_protocol.json');screen=read(HERE/'screen_results.json');audit=read(HERE/'independent_verification.json')
    assert all(not s['conditional_account_admission']and not s['predictive_gate']for s in screen.values())
    assert sum(s['actual_FA_calls']for s in screen.values())==6
    out=HERE/'runtime';summary_checks=[]
    for name,s in screen.items():
        for split,recorded in s['summaries'].items():
            folder=out/name/'diagnostics'/split/'analysis';values=panel(folder/'ic_series.csv').iloc[:,0].dropna().to_list()
            count=len(values);mean=fsum(values)/count;std=sqrt(fsum((v-mean)**2 for v in values)/(count-1))
            independent=dict(ic_mean=round(mean,6),ic_std=round(std,6),ir=round(mean/std,4),ic_positive_ratio=round(sum(v>0 for v in values)/count,4),ic_count=count)
            assert independent==recorded==read(folder/'ic_summary.json'),(name,split,independent,recorded)
            summary_checks.append(dict(factor=name,split=split,independent_summary=independent,exact_native_summary_match=True))
    save(HERE/'summary_readback.json',summary_checks)
    snapshot=out/'sdm/strategy_store.snapshot.sqlite';assert not snapshot.exists()
    with closing(sqlite3.connect((out/'sdm/strategy_store.db').as_uri()+'?mode=ro',uri=True))as source:
        with closing(sqlite3.connect(snapshot))as target:
            source.backup(target);target.commit();assert target.execute('PRAGMA journal_mode=DELETE').fetchone()[0]=='delete'
    with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True))as db:
        db.row_factory=sqlite3.Row
        rows=[dict(r)for r in db.execute('SELECT id,name,status,decay_horizon FROM artifacts')]
        assert len(rows)==2 and all(r['status']=='disabled'for r in rows)
        assert sorted(r['decay_horizon']for r in rows)==[21,252]
        benches=db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0];assert benches==0
    save(HERE/'actual_store_readback.json',dict(artifacts=rows,actual_bench_rows=benches,snapshot_sha256=sha(snapshot),journal_mode='delete'))
    old=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    for path,d in old['original14financial_files_exact'].items():assert sha(path)==d,path
    save(HERE/'original_baseline_readback.json',dict(original14financial_files_exact=old['original14financial_files_exact'],scope='14financial files only;not historical mutable SQLite custody'))
    from src.factors.registry import Registry
    reg=Registry();core=reg.list(zoo='core');stages={stage:sum(reg.get(n).meta['stage']==stage for n in core)for stage in ['upstream','research','validated']}
    assert len(core)==111 and stages==dict(upstream=3,research=102,validated=6)
    inputs=read(HERE/'input_verification.json');per_factor={}
    for name in p['factors']:
        d=read(out/name/'deduplication.json');coverage=list(inputs['coverage'][name].values())
        per_factor[name]=dict(**screen[name],finite_scores=inputs['finite_scores'][name],coverage_min=min(coverage),coverage_max=max(coverage),
            dedup_compared=len(d['compared']),dedup_skipped=len(d['skipped']),dedup_max=d['compared'][0],calendar_cagr=None,max_drawdown=None)
    result=dict(status='both_source_candidates_rejected',factors=per_factor,actual_Registry_primary_calls=2,actual_Registry_prefix_recomputations=12,
        actual_native_FA_calls=6,new_Registry_research_definitions=2,new_accepted_stock_alphas=0,core_inventory=stages,
        actual_native_accounts=0,actual_initial_benches=0,actual_SQLite_artifacts_disabled=2,
        independent_verification=audit,summary_checks=6,pair_correlation=read(out/'pair_correlation.json'),
        original_financial_files_unchanged=14,primary_rules_retuned=False,independent_oos=False,
        goal_complete=False,production_eligible=False,new_financial_market_dividend_action_requests=0,orders_submitted=0,services_changed=0)
    save(HERE/'results.json',result)
    names={'Size':'披露市值代理负对数','Price':'名义股价负对数'}
    lines=['# 规模与名义股价：两项原生预测筛选均未通过','',
        '复用原42个月末、固定2022美国495股和原基准资格。两项候选都按来源负方向冻结，',
        '不是根据本地收益选择符号或改变持有周期。数据覆盖充分，预测门槛没有通过；',
        '新增资金账户／bench均为0，候选CAGR和最大回撤为null。','',
        '| 候选 | 区间 | 原生IC均值 | IR | 正IC比例 | 结果 |','|---|---|---:|---:|---:|---|']
    labels={'all':'全42期','first_half':'前21期','second_half':'后21期'}
    for name,s in screen.items():
        for split,a in s['summaries'].items():lines.append(f"| {names[name]} | {labels[split]} | {a['ic_mean']:.6f} | {a['ir']:.4f} | {a['ic_positive_ratio']:.2%} | 未通过 |")
    lines+=['','三段均须满足冻结IC>0.03、IR>0.5、正IC比例>55%，至少24/12/12个有效日期、每期至少50股。',
        '没有反号、改变市值或价格单位、降低门槛、选择较好子区间或修改组合权重救回。','',
        '## 固定来源与适配边界','',
        '[Size.py](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/Size.py)',
        '和[Price.py](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/Price.py)',
        '固定为OpenSourceAP提交9f053398c4995651d822e90d81526d0644c6f3e5。',
        'Python/旧Stata均实际读取，4次新HTTP200的Git blob SHA1均与既有固定完整树一致；',
        '主表、树和GPL2许可按原哈希复用。8份非截断原生DocReader收据覆盖代码、元数据和完整许可，',
        '下载代码没有导入或执行；Banz1981、Blume/Husic1973原论文全文未读取。','',
        '来源原始输出分别为log(mve_c)、log(abs(prc))，方向表均为负。本地Registry独立实现负对数。',
        'Python直接读取monthlyCRSP并筛选shrcd10/11/12、exchcd1/2/3，旧Stata读取SignalMasterTable。',
        '本地固定2022股票身份不能认证CRSP代码过滤或原全市场样本。','',
        'Size分母复用原生industry_peer_inputs准入：同月、同决策日、183天披露股数、',
        '单一股份类别、已知整数拆股、股数原始行、精确名义报价与金额乘法。',
        '它仍是披露股数市值代理，不是认证的当期真实mve_c，也不是Fama-French SMB多空收益。',
        '已有academic_smb使用成交金额代理；两者属于相关规模／流动性研究，不因定义不同就认证为独立收益机制。','',
        'Price输入是原账户桥接文件的名义USD每股收盘价，不是复权风险指数或销售／盈利估值比。',
        '来源abs处理CRSP的带符号报价惯例；当前公开报价只准入有限正价格，零与无效值保留未知。',
        '拆股会改变此每股价格特征，即使公司经济价值不变；不能把低股价直接解释为低估值。','',
        'Size来源六月／12个月持有周期与本地月度检验不同，Price主表为十二月／1个月并以回归作为证据。',
        'Registry/SDM的252与21周期元数据是描述，不是已验证最优持有期。',
        '本地预测标签始终是原下一实际XNYS月末价格收益，19–23交易日、排除全部现金分红；',
        '没有把元数据周期、前瞻标签和实际资金调仓混为一谈，也没有复现原论文完整回归或组合。','',
        '## 原生执行、去重及独立核验','',
        '遵循项目0.1.18的factor-research和strategy-dev-manager接口，原生市场代理准入后，',
        '由Registry生成两项新增research分数，实际执行6次FactorAnalysisTool并读取IC和五组净值。',
        '两候选都未进入条件75/25组合及SignalEngine资金链，不把注册或分组净值当作原生账户回报。',
        '原组合USD10,000、2023-04-03至2026-09-30、Top10/drop1、自适应预算、整数股／现金结算／无杠杆、',
        '标准佣金率0.003（30bp）／最低USD1／滑点0.001和全项双倍压力合同均未改动。','']
    for name,a in per_factor.items():
        lines.append(f"{names[name]}：{a['finite_scores']:,}个有限分数，每月{a['coverage_min']}–{a['coverage_max']}股；限定缓存去重{a['dedup_compared']}项、跳过{a['dedup_skipped']}项，最大平均绝对Pearson {a['dedup_max']['mean_abs_pearson']:.6f}。")
    lines+=['',f"两新分数的平均绝对Pearson为{result['pair_correlation']['mean_abs_pearson']:.6f}；缓存去重没有触发>0.99，但不覆盖整个Registry或证明独立alpha。",
        '42项测试通过。独立核对20,790个原桥接报价、20,790个准入状态和16,886个已知市值代理，',
        '两项共37,232个特征与独立标量负对数逐格一致；12次Registry未来扰动／截断重算一致。',
        f"实际168行IC（含重叠半段）与840个分组净值点复核，最大误差分别{audit['max_IC_error']:.3g}、{audit['max_group_NAV_error']:.3g}；六份统计摘要另以独立标量均值／方差精确核对。",
        '原先2217格精确报价绑定差异继续未知，没有为覆盖增加放宽容差。',
        '两个隔离SDM记录真实disabled，周期元数据252/21与Registry一致，实际bench_history为0；',
        'SQLite稳定备份切换DELETE日志模式，备份与实际读回同存。',
        'core库存111=3upstream＋102research＋6validated crypto；新增有效股票alpha为0。','',
        '原34.40%年化／19.98%回撤基准的14份资金文件SHA保持一致。',
        '50%年化／25%回撤目标仍未完成。本结论只针对已观察固定股票池和本地月度适配，',
        '不能概括整个规模或名义股价研究；没有新增财务、行情、分红或公司行动采集，没有订单、部署或服务修改。','',
        '证据：[协议](research_protocol.json)、[结果](results.json)、[实际FA](screen_results.json)、',
        '[独立核验](independent_verification.json)、[摘要核对](summary_readback.json)、',
        '[来源读取](native_document_readback.json)、[测试](test_receipt.json)。','']
    (HERE/'README.md').write_text('\n'.join(lines))
    for path,d in {**read(HERE/'implementation_freeze.json')['owner_hashes'],**read(HERE/'implementation_freeze.json')['input_hashes']}.items():assert sha(path)==d,path
    print('FINALIZED_SIZE_PRICE_REJECTIONS',per_factor['Size']['finite_scores'],per_factor['Price']['finite_scores'],flush=True)


if __name__=='__main__':main()
