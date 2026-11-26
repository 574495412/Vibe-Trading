"""Retain the source-admission decisions and native predictive rejection."""
from datetime import datetime,timezone
from pathlib import Path
import json,platform,sqlite3,shutil
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def main():
    assert not(HERE/'evidence_manifest.json').exists()
    p=read(HERE/'research_protocol.json');f=read(HERE/'implementation_freeze.json');r=read(HERE/'screen_results.json')
    a=read(HERE/'independent_verification.json');v=read(HERE/'input_verification.json')
    for group in ['owner_hashes','input_hashes']:
        for name,digest in f[group].items():assert sha(name)==digest,name
    correction=read(HERE/'audit_correction.json')
    for kind in ['old','new']:assert sha(correction[kind+'_auditor'])==correction[kind+'_sha256']
    assert r['actual_factor_analysis_calls']==3 and r['input_coverage_gate'] and not r['conditional_account_admission']
    assert not r['predictive_gate'] and not r['duplicate'] and a['actual_SQLite_status']=='disabled' and a['actual_bench_rows']==0
    assert a['actual_IC_rows']==84 and a['actual_group_NAV_points']==420 and a['independent_nominal_price_label_cells']==20314
    assert '63 passed'in(HERE/'tests_final.log').read_text()
    folder=HERE/'runtime/analysis';dbpath=folder/'sdm/strategy_store.db';backup=HERE/'runtime/strategy_store_snapshot.db'
    with sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)as db,sqlite3.connect(backup)as snap:
        assert db.execute('select count(*)from bench_history').fetchone()[0]==0
        assert db.execute("select count(*)from artifacts where status='disabled'").fetchone()[0]==1
        db.backup(snap)
    save(HERE/'actual_store_readback.json',dict(actual_initial_benches=0,disabled_artifacts=1,snapshot_path=str(backup),snapshot_sha256=sha(backup),logical_snapshot_after_terminal_run=True))
    original=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    for name,digest in original['original14financial_files_exact'].items():assert sha(name)==digest,name
    save(HERE/'original_baseline_readback.json',original)
    dedup=read(folder/'deduplication.json')
    status=dict(status='source_and_native_predictive_study_complete_candidate_rejected',source_candidates=3,
        source_admitted_Predictors=1,source_Placebos_not_promoted=2,new_Registry_research_definitions=1,
        current_core_inventory=106,upstream=3,research=97,validated_crypto=6,new_accepted_stock_alphas=0,
        actual_factor_analysis_calls=3,native_accounts=0,actual_initial_benches=0,account_CAGR=None,account_max_drawdown=None,
        tests_passed=63,prior14financial_hashes_exact=True,goal_complete=False,independent_OOS=False,
        production_eligible=False,new_financial_requests=0,new_market_requests=0,new_dividend_action_requests=0,orders=0,services_changed=False)
    save(HERE/'final_status.json',status)
    lines=['# 销售增长减库存增长：原生预测检验拒绝','',
        '完成三项公开源码来源核对，只将一项Predictor进入原生输入和预测检验；另两项是Placebo，未升级为有效因子。新销售／库存信号的数据覆盖及所列缓存去重通过，但全窗口和前后半段预测门槛均未通过。新增账户0、实际bench0，账户年化/回撤未测试，不能用分组曲线代替资金结果。50%年化/25%回撤目标未完成。','',
        '## 固定来源和区别','',
        '固定[OpenSourceAP/CrossSection@9f053398](https://github.com/OpenSourceAP/CrossSection/tree/9f053398c4995651d822e90d81526d0644c6f3e5)，六份Python/旧Stata原文GET均200并与完整固定树Git blob SHA一致；SignalDoc和GPL2沿用已封存字节。只阅读来源并独立实现数学公式，不导入、执行来源信号或资金脚本。未读Abarbanell/Bushee1998完整原论文。','',
        '| 来源信号 | 固定来源分类 | 本轮处理 |','|---|---|---|',
        '| GrSaleToGrInv | Predictor / 2_likely / 正向 | 原生输入、Registry及3次FA |',
        '| GrSaleToGrReceivables | Placebo / indirect | 不作为已有有效预测因子准入，不实施 |',
        '| GrGMToGrSales | Placebo / indirect | 不作为已有有效预测因子准入，不实施 |','',
        '正向公式是销售相对12/24个月前均值的增长，减库存相同口径增长；主公式NaN时才采用来源12个月后备公式。零分母不补值，实际有限零值/带符号值保留。它是销售与库存的不平衡，不等于此前库存变化/资产或销售增长减SG&A；保留那些失败，不调其参数救回。原毛利Placebo定义的是SALE−COGS的增长，不是毛利率比例，且Python版本含1e−12分母保护；两种描述不可混同。','',
        '## 原生输入与真实覆盖','',
        '本地项目0.1.18/HEAD915f2713加明确本地扩展。新增annual_sales_inventory复用现有原生年度收入选择器与accepted+1h时钟，只接收同accession/form/filed、USD、330–400天当期年度收入和当期财政末InventoryNet点值；SG&A不参与这组输入。新报告缺失、别名冲突、错误单位及过期不回退旧报告；不拿组件、上一年比较数、季度数或缺失0代替。','',
        f"全部复用既有原始SEC缓存，重建66个真实XNYS月末、{v['historical_issuer_snapshots']}个发行人状态、{v['stock_month_states']}个股票决策状态。每期原合格股票{min(v['known_by_decision'].values())}–{max(v['known_by_decision'].values())}只、有效分数{v['raw_finite_cells']}个，其中主公式{v['source_primary_cells']}、后备{v['source_fallback_cells']}。{v['original_selected_annual_id_checks']}个既有年度身份核对一致，元数据错误0。",'',
        '12/24滞后按当时已知的完整日历月份快照定位，不是行偏移或今天申报的比较年度。可用年龄沿原年度输入550天；SEC字段/接受时钟不等于Compustat六个月滞后、原六月年度等权多空或原论文多变量排名回归。当前CompanyFacts哈希不认证当年API首次出现或修订版本。','',
        '新Registry core_sales_growth_inventory_growth保持research。当前core106=3upstream+97research+6已验证crypto，不等于106个已验证股票alpha；没有修改Registry通用算法或旧因子代码。','',
        '## 预测结果','',
        '| 区间 | IC | IR | 正IC比例 |','|---|---:|---:|---:|']
    for key,label in [('all','完整42月'),('first_half','前21月'),('second_half','后21月')]:
        s=r['summaries'][key];lines.append(f"| {label} | {s['ic_mean']:.6f} | {s['ir']:.4f} | {s['ic_positive_ratio']:.2%} |")
    lines+=['',
        '冻结门槛要求三段均IC>0.03、IR>0.5、正IC比例>55%，并满足样本期数。结果不通过，停止组合和资金账户。没有改方向、窗口、字段、滞后、后备分支、分组或权重来改善结果。标签是下一XNYS月末名义价格回报，实际19–23交易日，沿原可用性掩码且不含现金分红；不是固定21日，更不是持有期改变。冻结前已纠正继承文案中的21日描述，数值CSV始终不变。','',
        f"所列缓存中{len(dedup['compared'])}个面板有足够共同支持，另{len(dedup['skipped'])}个跳过；最大平均绝对Pearson为{dedup['compared'][0]['mean_abs_pearson']:.6f}，未触发>.99重复门槛。与旧销售/SG&A约0.4861、库存变化/资产约0.3487；这只是所列缓存的比较，不证明全库独立alpha，也不抵消预测失败。",'',
        '## 独立核对与状态','',
        f"63项新输入、原年度、nullable依赖与全core检查通过。独立从原事实/申报元数据重选{a['raw_historical_snapshots']}个状态、{a['independently_selected_annual_ids']}个已知年度身份，检查{a['raw_known_field_values']}个已知字段、{a['raw_source_rows']}条源记录及124740个日历滞后单元。Decimal核对全部分数，最大误差{a['maximum_factor_error']:.3g}；20314个标签逐项按原始价格端点和非普通事件掩码核对。",'',
        f"原生未来前缀检查覆盖495个发行人，其中{v['issuers_with_actual_future_rows']}个含{v['actual_future_fact_rows']}条实际未来事实，真实扰动/截断后历史结果精确一致；另3个Registry前缀检查。3次实际FA共{a['actual_IC_rows']}个IC行、{a['actual_group_NAV_points']}个五组净值点逐项核对，最大误差分别{a['maximum_IC_error']:.3g}/{a['maximum_group_NAV_error']:.3g}。分段与全窗口重叠，不能称84个独立月份。",'',
        '一个隔离SDM记录disabled，真实SQLite bench0并保存稳定逻辑快照。原基准14财务文件当前哈希仍一致，不认证原始可变SQLite历史字节保管。预检首次2失败/61通过，是全core合成夹具未提供新因子字段，已在真实暴露前修正；首个辅助审计保留旧sga初始化键导致KeyError，旧稿/失败日志保留，v2只修正辅助键，未重跑原生快照或FA。','',
        '没有新增财务、行情、分红或公司行动请求，没有订单、部署、服务变更、提交或推送；固定股票池/窗口已反复观察，不是独立样本外。预测失败不是已测资金亏损，账户CAGR/DD保持null。','',
        '证据：[来源准入](source_admission.json)、[冻结协议](research_protocol.json)、[实现/输入冻结](implementation_freeze.json)、[实际原生筛选](screen_results.json)、[输入及前缀核验](input_verification.json)、[独立核对](independent_verification.json)、[SQLite读回](actual_store_readback.json)、[最终状态](final_status.json)。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    import numpy,pandas
    save(HERE/'runtime_environment.json',dict(python=platform.python_version(),platform=platform.platform(),numpy=numpy.__version__,pandas=pandas.__version__))
    print('SALES_INVENTORY_READY_TO_SEAL',v['raw_finite_cells'],a['actual_group_NAV_points'],flush=True)
if __name__=='__main__':main()
