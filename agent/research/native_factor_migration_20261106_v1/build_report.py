"""Render verified native results and bind completion evidence."""
from pathlib import Path
import hashlib
import json
from datetime import datetime,timezone

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

p=read(HERE/'protocol.json');main=read(HERE/'verification_full_v2.json');ablation=read(HERE/'verification_allocator_control_v2.json');factor=read(HERE/'factor_results.json');audit=read(HERE/'source_audit.json')
assert len(main['accounts'])==32 and main['complete']==28 and main['failed']==4 and ablation['complete']==3
for path,expected in p['inputs'].items():assert sha(Path(path))==expected,path
for row in p['price_manifest']:assert sha(Path(row['path']))==row['sha256'],row['path']
protected={path:sha(Path(path))==expected for path,expected in audit['protected_source_hashes'].items()}
release=Path.home()/'.vibe-trading/longbridge-paper-10000/execution_release.json'
assert all(protected.values()) and sha(release)==audit['protected_release_sha256']
assert '301 passed' in (HERE/'runs/final_tests.log').read_text()
rows=main['accounts'];complete=[r for r in rows+ablation['accounts'] if r['complete']]
lookup={(r['name'],r['cost'],r['claim']):r for r in rows if r['complete']}
allocator=[]
for old in ablation['accounts']:
    new=lookup[(old['name'],old['cost'],old['claim'])]
    allocator.append({'name':old['name'],'old_cagr':old['calendar_cagr'],'completed_cagr':new['calendar_cagr'],'cagr_delta':new['calendar_cagr']-old['calendar_cagr'],'old_average_gross':old['average_gross'],'completed_average_gross':new['average_gross']})
increments=[]
for cost in ['standard','stress']:
 for claim in ['gross','zero']:
    eq,combo,mom=[lookup[(name,cost,claim)] for name in ['EQ','EQ_M12','M12_common']]
    increments.append({'cost':cost,'claim':claim,'EQ_minus_M12':eq['calendar_cagr']-mom['calendar_cagr'],'combination_minus_EQ':combo['calendar_cagr']-eq['calendar_cagr'],'combination_minus_M12':combo['calendar_cagr']-mom['calendar_cagr'],'equal_common_increment':None,'equal_common_reason':'PARA unresolved material action'})
summary={'status':'NATIVE_MIGRATION_AND_BOUNDED_RESEARCH_COMPLETED','primary_engine':'Vibe-Trading native BaseEngine/GlobalEquityEngine with disclosed local extensions',
         'main_scenarios':32,'main_complete':28,'main_failed_unknown':4,'allocator_control_scenarios':3,'verified_v2_bench_records':31,
         'native_factor_analysis':factor,'accounts':rows,'allocator_comparison':allocator,'combination_increment':increments,
         'economic_decision':{'EQ':'REJECT','EQ_M12':'REJECT','M12_common':'CONTROL_UNDERPERFORMS_SPY','equal_common':'UNKNOWN_PARA','MTUM':'OBSERVED_CONTROL_OUTPERFORMANCE_NOT_NEW_ALPHA'},
         'independent_oos_verified':False,'promotion_eligible':False}
save(HERE/'results_summary.json',summary)
verification={'status':'PASS_FOR_COMPLETED_NATIVE_ACCOUNTS_UNKNOWN_RUNS_RETAINED','tests_passed':301,'equity_rows':sum(r['equity_rows'] for r in complete),'native_fills':sum(r['fill_count'] for r in complete),'target_cells_checked':sum(r['target_cells_checked'] for r in complete),
              'max_nav_reconciliation_error':max(r['max_nav_error'] for r in complete),'max_cash_reconciliation_error':max(r['max_cash_error'] for r in complete),
              'source_inputs_hash_verified':len(p['inputs']),'prepared_price_files_hash_verified':len(p['price_manifest']),'protected_sources_unchanged':protected,'protected_release_unchanged':True,'lint':'PASS','diff_check':'PASS','format_only_ast_equal':read(HERE/'format_only_receipt.json')['ast_equal']}
save(HERE/'verification_summary.json',verification)
lines=['# 原生因子研究迁移：完成，两个候选淘汰','',
'本轮已通过项目原生 factor registry/factor_analysis、假设→配置→SignalEngine→backtest→关联→bench 全链完成。主要证据由原生引擎生成；账户模块有明确标注的本地扩展。没有将旧独立模拟重新登记成官方结果。', '',
'32 个主场景中 28 个完整完成并记录 bench，4 个等权共同样本场景因 PARA 未解决的 Class B 选举兼并权益而原生失败，完整收益为未知。另 3 个原生分配器对照完整完成，合计 31 个 v2 bench。SPY 冒烟运行和中断的 v1 调试批次不重复计入主研究。','',
'## 同契约收益','',
'1 万美元；2023-01-03 至 2026-09-30；整股、无杠杆、结算现金约束、含分红与交易成本。下表应收款按毛额计净值但未知到账款不可用于买入。CAGR 由原生净值按实际日历时间计算；原生 metrics 的 252-bar annual_return 另保留在 JSON，不混用。','',
'| 策略或对照 | 标准成本 CAGR | 压力成本 CAGR | 标准最大回撤 | 相对 SPY 年化差 |','|---|---:|---:|---:|---:|']
labels={'EQ':'EQ','EQ_M12':'EQ / M12','M12_common':'M12 共同样本','SPY':'SPY','QUAL':'QUAL','MTUM':'MTUM','quality_momentum':'QUAL / MTUM 50:50'}
for name,label in labels.items():
 a=lookup[(name,'standard','gross')];b=lookup[(name,'stress','gross')]
 lines.append(f"| {label} | {a['calendar_cagr']:.2%} | {b['calendar_cagr']:.2%} | {abs(a['max_drawdown']):.2%} | {a['cagr_minus_spy']*100:+.2f} pp |")
lines += ['', 'EQ、EQ/M12 在标准和压力成本下均落后 SPY。组合在四种成本/权益条件下均未超过 M12 单因子，不能声称 EQ 带来组合增量。完整等权共同样本对照未知，因此相对它的增量不作结论。MTUM 与 QUAL/MTUM 在这段已观察历史中领先 SPY；它们是对照，不是本轮发现的新策略，也未通过独立样本外验证。','',
'资金利用率和费用说明了部分差距：标准场景三个股票组合平均股票敞口约 66%–67%，SPY 约 98%；股票组合记录费用约 1,082–1,187 美元，SPY 约 90 美元（滑点已体现在原生成交价中，不再重复加收）。这不是因果归因或调高仓位的依据。','',
'## 原生因子分析','',
'45 个形成月份、相同冻结共同样本、行业最少 10 家公司，排名与原始精确分数逐格一致。未来标签是下一月调整收盘价毛收益，仅作预测诊断。18 个 issuer-period 因重大事件或缺失端点保持未知，不补成零。','',
'| 因子 | 平均 IC | IR | IC 为正比例 |','|---|---:|---:|---:|']
for name,r in factor['results'].items():lines.append(f"| {name} | {r['ic_mean']:.4f} | {r['ir']:.4f} | {r['ic_positive_ratio']:.2%} |")
lines += ['', '三者均未达到项目工作流 IR ≥ 0.5 的门槛；EQ 和组合的 IC 也未达到 0.03。分组权益、逐期 IC 和完整缺失清单保留在因子产物中。标签排除了未知事件，因此这些 IC 不能当作完整全市场无偏验证。','',
'## 余款分配修复','',
'修复位于原生订单计划：按原始意图、整股和实际增量费用填补可行余款，不突破现金或原始目标上限。下面只比较标准成本、毛额应收条件，未据此改选参数。','',
'| 账户 | 原生旧分配 CAGR | 补足后 CAGR | 变化 | 平均股票敞口：旧→新 |','|---|---:|---:|---:|---:|']
for a in allocator:lines.append(f"| {labels[a['name']]} | {a['old_cagr']:.2%} | {a['completed_cagr']:.2%} | {a['cagr_delta']*100:+.2f} pp | {a['old_average_gross']:.2%} → {a['completed_average_gross']:.2%} |")
lines += ['', '补足提高了资金利用率，却不是稳定增收：EQ 和 M12 收益略降、组合收益提高。保留这些负面结果，不能把执行正确性写成盈利能力。','',
'## 验收与限制','',
f"301 项测试通过；独立核验 {verification['equity_rows']:,} 条日净值、{verification['native_fills']:,} 笔成交及 {verification['target_cells_checked']:,} 个目标权重单元。最大净值误差 {verification['max_nav_reconciliation_error']:.3g} 美元，最大现金误差 {verification['max_cash_reconciliation_error']:.3g} 美元；所有失败运行没有成功 bench。输入散列、实际 bench 回读和运行发布保护散列均核对。",
'', 'EQ、EQ/M12 的主场景及其分配器对照已通过原生 API 将假设记为 rejected、策略记为 disabled，bench 历史保留。未解决的对照保持 unknown，未伪造通过。所有账户仅在隔离研究库内；真实订单数为 0，现有长桥发布及其保护文件未变。', '',
'固定 2022 股票群、原季度财报认证、公司行动完整性、实际交付时钟、容量、税务和独立样本外仍有限制。原生开盘 NAV 定量和末日扣费平仓，与旧独立模拟口径不同，因此旧、新收益不能当作只改了一个分配器的收益对比。本轮三个原生关闭补足对照才是该项对比。', '',
'后续研究继续使用同一官方流程。当前经济判定是淘汰两个候选，不重新调权重救活；如开展新假设，须另行冻结来源、版本、样本和门槛。', '',
'证据入口：[账户及增量 JSON](results_summary.json)、[核验摘要](verification_summary.json)、[主场景逐账户核验](verification_full_v2.json)、[来源边界及账户契约](NATIVE_CONTRACT.md)、[冻结协议](protocol.json)。每个账户 JSON 均含实际 run_dir，可查配置、原生日志、成交、日净值、公司行动账、现金账、工具回执及 bench 回读。']
(HERE/'README.md').write_text('\n'.join(lines)+'\n')
# Seal final reviewable source and report state, not large raw datasets twice.
files=[HERE/'README.md',HERE/'NATIVE_CONTRACT.md',HERE/'protocol.json',HERE/'protocol_v1.json',HERE/'source_audit.json',HERE/'results_summary.json',HERE/'verification_summary.json',HERE/'verification_full_v2.json',HERE/'verification_allocator_control_v2.json',HERE/'factor_results.json',HERE/'format_only_receipt.json',HERE/'upstream_cash_hooks.patch',HERE/'runs/final_tests.log']
files += [HERE/name for name in ['prepare_inputs.py','run_native.py','verify_native.py','finalize_records.py','build_report.py']]
files += [ROOT/name for name in ['agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py','agent/backtest/engines/us_cash_account.py','agent/backtest/loaders/local_loader.py','agent/src/core/runner.py','agent/src/tools/backtest_tool.py','agent/src/factors/zoo/core/earnings_common_rank.py','agent/src/factors/zoo/core/momentum_common_rank.py','agent/tests/test_us_equity_execution_contract.py','agent/tests/test_frozen_common_factor_ranks.py','agent/tests/test_local_loader.py','agent/tests/test_backtest_records_bench.py']]
for batch in ['full_v2','allocator_control_v2']:
 files += [HERE/'runtime'/batch/n for n in ['batch_receipt.json','accounts.json','final_lifecycle_receipts.json']]
completion={'status':'COMPLETE_WITH_REJECTED_CANDIDATES_AND_EXPLICIT_UNKNOWN_CONTROL','at_utc':datetime.now(timezone.utc).isoformat(),'goal_scope_completed':True,'all_main_scenarios_attempted':True,'successful_main_scenarios':28,'failed_unknown_main_scenarios':4,'allocator_controls_completed':3,'verified_bench_rows':31,'economic_success':False,'independent_oos_verified':False,'paper_admission':False,'real_orders_submitted':0,'protected_release_unchanged':True,'remaining_data_limitations':['PARA election/successor contract unresolved; equal-common full return unknown','Capacity, tax, custody timestamps and independent OOS not verified'],'files_sha256':{str(f):sha(f) for f in files}}
save(HERE/'completion.json',completion)
save(HERE/'checkpoint.json',{'status':completion['status'],'completion_file':str(HERE/'completion.json'),'native_research_completed':True,'native_bench_rows':31,'economic_success':False,'unknown_controls':4,'real_orders_submitted':0})
print(json.dumps({'status':completion['status'],'verification':verification,'report':str(HERE/'README.md')},ensure_ascii=False))
