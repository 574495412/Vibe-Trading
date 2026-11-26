"""Report only audited native accounts and their explicit evidence gaps."""
from pathlib import Path
import json
import shutil
import sqlite3
import sys

import numpy as np
import pandas as pd
from scipy.stats import ttest_1samp
from common import HERE, ROOT, PRIOR, read, save, sha
sys.path.insert(0,str(ROOT/'agent'))
from src.quantlib.multipletesting import benjamini_hochberg
from src.strategy_store.sqlite_store import SqliteStrategyStore
from src.strategy_store.models import ArtifactStatus
from src.hypotheses import HypothesisRegistry


def pct(x):return f'{100*x:.2f}%'
def metric(r,name='calendar_cagr'):return pct(r[name]) if r['complete'] else 'UNKNOWN'


def main():
    p=read(HERE/'protocol.json');e=read(HERE/'results.json');rows=e['accounts']
    stress=read(HERE/'halt_stress_results.json')
    diagnostic=read(HERE/'runtime/diagnostics/factor_receipts.json');tests=[]
    prior_diagnostic=read(PRIOR/'runtime/diagnostics_v3/factor_receipts.json')
    combined=[]
    for family,records in [('prior',prior_diagnostic),('current',diagnostic)]:
        for row in records:
            result=row['result'];prob=1.
            if result['status']=='ok' and result['ic_count']>=12:
                series=pd.read_csv(Path(result['output_dir'])/'ic_series.csv',index_col=0).iloc[:,0]
                prob=float(ttest_1samp(series,0).pvalue)
                if not np.isfinite(prob):prob=1.
            combined.append(prob)
            if family=='current':tests.append({k:row[k] for k in ['horizon','offset','slice','factor']}|
                {k:result.get(k) for k in ['status','ic_mean','ir','ic_count','ic_positive_ratio','long_short_spread']}|
                result.get('group_final_equity',{})|{'raw_p':prob})
    fdr=benjamini_hochberg([r['raw_p'] for r in tests],fdr=.05);joint=benjamini_hochberg(combined,fdr=.05)
    for r,q,passed in zip(tests,fdr.adjusted_p_values,fdr.rejected,strict=True):r.update(adjusted_p=float(q),rejected=bool(passed))
    pd.DataFrame(tests).to_csv(HERE/'factor_summary.csv',index=False)
    save(HERE/'selection_risk.json',{'current_tests':len(tests),'current_bh_rejections':fdr.n_rejected,
        'prior_plus_current_tests':len(combined),'joint_bh_rejections':joint.n_rejected,
        'caveat':'Supplemental IC t/BH sensitivity, not independent OOS or guaranteed realized FDR. Both campaigns already observed; account strategy search not statistically cleared.'})
    pd.DataFrame([{k:v for k,v in r.items() if k!='segments'} for r in rows]).to_csv(HERE/'account_summary.csv',index=False)
    main_rows=[r for r in rows if r['group']=='primary'];repair=[r for r in rows if r['group']=='repair']
    repair_summary={'old_unknown':len(repair),'now_complete':sum(r['complete'] for r in repair),
        'still_unknown':sum(not r['complete'] for r in repair),'old_results_sha256':sha(PRIOR/'results.json'),
        'rules_changed':'Native partial capacity and evidenced suspension contract. Same old target fields/cash/events/fees/lots; not old return rehabilitation.'}
    save(HERE/'repair_summary.json',repair_summary)
    old={r['key']:r for r in read(PRIOR/'results.json')['accounts']}
    pd.DataFrame([{'old_key':r['prior_key'],'old_failure':old[r['prior_key']]['failure_reason'],
        'new_key':r['key'],'new_complete':r['complete'],'new_failure':r.get('failure_reason',''),
        'new_calendar_cagr':r.get('calendar_cagr'),'new_run_dir':r['run_dir'],'actual_bench_rows':r['bench_rows']} for r in repair]).to_csv(HERE/'repair_map.csv',index=False)
    reasons=pd.Series([r['failure_reason'] for r in rows if not r['complete']],dtype=object).value_counts().to_dict()
    save(HERE/'failure_counts.json',reasons)
    store=SqliteStrategyStore(db_path=HERE/'runtime/accounts_v2/strategy_store.db')
    hypotheses=HypothesisRegistry(path=HERE/'runtime/accounts_v2/hypotheses.json');lifecycle=[]
    for r in rows:
        benching=r['complete'] and r['sharpe']>.5 and r['max_drawdown']>-.30
        status=ArtifactStatus.BENCHING if benching else ArtifactStatus.DISABLED
        reason='Historical metrics only; unqualified for deployment' if benching else ('Incomplete native account: UNKNOWN' if not r['complete'] else 'Historical minimum metrics failed')
        store.update_status(r['artifact_id'],status,reason=reason)
        h=hypotheses.update(r['hypothesis_id'],status='testing' if benching else 'rejected',invalidation_notes=reason)
        if r['complete']:assert any(card['backtest_run_dir']==r['run_dir'] for card in h.run_cards)
        lifecycle.append({'key':r['key'],'status':status.value,'reason':reason})
    save(HERE/'lifecycle.json',{'decisions':lifecycle,'deployment_approved':0})
    lines=['# 港股低波动与风险调整动量：容量、停牌、周期及阶段验证','',
        '本轮在固定 2019 年末 50 只历史队列上继续研究。评估 2021-01-04 至 2026-09-30，行情从 2018 年预热；'
        '63 日是待验证调仓间隔，低波动因子的 63 日回看与持有周期分别处理。研究候选已见过上轮结果，不能称为独立样本外确认。','',
        f"完成 {len(diagnostic)} 次原生 factor_analysis、{e['native_attempts']} 个正式原生账户尝试；"
        f"{e['completed']} 个完整账户和实际 bench，{e['unknown']} 个 UNKNOWN。另有9个原停牌失败的零估值补充原生重跑，"
        f"{stress['completed']} 个完整、{stress['unknown']} 个 UNKNOWN；两组分库存储。未部署、未下单、未更改运行中的交易服务。",'',
        '|场景组|尝试|完整且有实际 bench|UNKNOWN|','|---|---:|---:|---:|',
        *[f"|{group}|{sum(r['group']==group for r in rows)}|{sum(r['group']==group and r['complete'] for r in rows)}|{sum(r['group']==group and not r['complete'] for r in rows)}|" for group in ['primary','control','repair']],
        '', '## 上轮 UNKNOWN 的对应重跑','',
        f"对上轮 65 个失败账户逐一复用原股票、原目标字段、原费用/应收/事件/整手，增加部分成交和已公告停牌处理。"
        f"其中 {repair_summary['now_complete']} 个取得新的完整原生证据，{repair_summary['still_unknown']} 个仍 UNKNOWN。"
        '旧失败和旧 bench 不修改；新结果成立于新执行规则，不能把旧运行追认为成功。','',
        '执行容量仍为前一交易所交易日成交量的 0.1%，未提高阈值。计划买卖差额只成交可容纳的整手数，重新计算原生保证金与费用；'
        '剩余日单取消，到下一个原定调仓日按当时持仓和目标重新计算。这里没有每天重试或每天恢复目标权重。'
        '小于一整手时不成交、不收费；卖出所得仍按 T+2 锁定，不能资助同日买入。'
        '终点清仓也受当日剩余容量约束；不能完成则保留失败，不虚构清仓。','',
        '碧桂园持仓从公告的 2024-04-02 停牌日起保留原股数，直到公告的 2025-01-21 复牌。'
        '停牌期分别使用末次成交价和零估值，均不能花用；复牌后用真实报价重新估值，零估值情景不是已实现全损。'
        '复牌首日缺前一交易日真实成交量，不借用停牌前数月的成交量交易；最早下一交易日才可能按已观察成交量成交。'
        '不得预知复牌退出，未知缺报价和未支持公司行动仍失败。','',
        '## 63 日组合及成本/估值敏感性','',
        'main 的 lowvol/riskadj 是两个注册单因子；blend 为两者截面百分位各 50%；tilt 仅在先前已观察的 2800 行情阶段倾斜：'
        '上涨低波动/动量 25/75、震荡 50/50、风险 75/25。未用本轮收益拟合这些权重。'
        '主研究统一这两个因子的可用股票掩码；65 个修复重跑保持上轮七因子的共同掩码，不把两者当作完全匹配的因子对照。','',
        'HKD100,000、Top5、80% 目标预算；标准费用双边 50bp/最低15、滑点10bp；压力费用100bp/最低30、滑点20bp。'
        '未知应收分别毛额/零估值，均不可花用。当前整手表仍是未经连续历史认证的回溯数量情景。','',
        '|方法|停牌估值|标准毛额 CAGR|压力毛额 CAGR|标准应收零值 CAGR|压力应收零值 CAGR|完整场景|',
        '|---|---|---:|---:|---:|---:|---:|']
    def case(h,policy,cost,claim,halt):
        return next(r for r in main_rows if (r['horizon'],r['policy'],r['cost'],r['claim'],r['halt'])==(h,policy,cost,claim,halt))
    for policy in p['policies']:
        for halt in p['halt_marks']:
            group=[case(63,policy,c,q,halt) for c,q in [('standard','gross'),('stress','gross'),('standard','zero'),('stress','zero')]]
            lines.append(f"|{policy}|{halt}|"+'|'.join(metric(r) for r in group)+f"|{sum(r['complete'] for r in group)}/4|")
    focus=[r for r in main_rows if r['horizon']==63 and r['policy']=='blend' and r['complete']]
    if focus:
        lines+=['',f"63 日等权组合完整情景的净年化范围为 {pct(min(r['calendar_cagr'] for r in focus))}–{pct(max(r['calendar_cagr'] for r in focus))}，"
            f"回撤范围 {pct(min(-r['max_drawdown'] for r in focus))}–{pct(max(-r['max_drawdown'] for r in focus))}。"
            '阶段倾斜的标准成本毛额收益更高，不代表它在压力/零值情景持续优于等权；不据此挑选最佳周期。'
            '低波动单因子账户在红股交付处理处失败，不能宣称已经证明组合优于两个完整单因子。']
    paired=pd.read_csv(HERE/'halt_stress_comparison.csv')
    held=sum(r.get('suspension_held_sessions',0)>0 for r in main_rows if r['complete'])
    lines+=['',f'主研究完整账户中实际持有停牌股的场景为 {held} 个；没有持仓的末价/零值结果一致并不验证停牌风险。'
        '因此按上轮9个真实持仓缺报价失败清单另冻补充协议，保持原信号/费用/应收，仅使用零停牌估值进行9个独立原生重跑。'
        '这9项按旧失败类型选择，不按本轮收益选择；不扩大策略优选池。','',
        '|原失败场景|末价情景 CAGR|零值情景 CAGR|末价/零值回撤|零值实际停牌持仓日|',
        '|---|---:|---:|---:|---:|']
    for _,r in paired.iterrows():
        a=pct(r.last_cagr) if r.last_complete else 'UNKNOWN';b=pct(r.zero_cagr) if r.zero_complete else 'UNKNOWN'
        dd=(pct(-r.last_drawdown) if r.last_complete else 'UNKNOWN')+'/'+(pct(-r.zero_drawdown) if r.zero_complete else 'UNKNOWN')
        lines.append(f'|{r.prior_key}|{a}|{b}|{dd}|{int(r.zero_held_halt_sessions) if r.zero_complete else "UNKNOWN"}|')
    lines+=['','## 周期对照：固定等权组合','',
        '|调仓交易日|标准毛额 CAGR|压力毛额 CAGR|标准应收零值 CAGR|压力应收零值 CAGR|压力零值回撤|标准毛额平均股票敞口|实际平均持有 bar|',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for h in p['horizons']:
        group=[case(h,'blend',c,q,'last') for c,q in [('standard','gross'),('stress','gross'),('standard','zero'),('stress','zero')]]
        a,b=group[0],group[-1]
        lines.append(f'|{h}|'+ '|'.join(metric(r) for r in group)+'|'+(pct(-b['max_drawdown']) if b['complete'] else 'UNKNOWN')+'|'+
            (pct(a['average_gross_exposure']) if a['complete'] else 'UNKNOWN')+'|'+
            (f"{a['native_average_closed_trade_holding_bars']:.1f}" if a['complete'] else 'UNKNOWN')+'|')
    lines+=['','2800 同口径控制为 80% 初始预算买入持有，执行相同费用、应收及现金约束；不是指数总回报本身。','',
        '|费用|应收估值|控制净 CAGR|回撤|平均股票敞口|', '|---|---|---:|---:|---:|']
    for r in rows:
        if r['group']=='control':
            lines.append(f"|{r['cost']}|{r['claim']}|{metric(r)}|"+(pct(-r['max_drawdown']) if r['complete'] else 'UNKNOWN')+'|'+
                (pct(r['average_gross_exposure']) if r['complete'] else 'UNKNOWN')+'|')
    lines+=['','费用后的净收益与回撤来自原生连续账户。平均持有 bar 是原生 avg_holding_days 旧字段实际所指的交易 bar；'
        '连续入选、部分成交、整手和结算会使其不同于调仓间隔。低回撤必须连同实际敞口解释，未做风险暴露匹配。','',
        '## 行情阶段的净收益归因','',
        '将同一原生账户每日费用后收益按前收盘观察到的 2800 阶段分配；以下展示末次成交价停牌估值、标准成本、应收毛额。'
        '表中的累计增长是该阶段各日收益相乘的归因值，不是能够单独买卖的阶段账户，也不年化不连续日期。'
        '三阶段 log 收益之和已核对等于整段账户 log 收益。所有费用/应收/停牌情景见 stage_attribution.csv。','',
        '|周期|方法|上涨增长/交易日|震荡增长/交易日|风险增长/交易日|',
        '|---|---|---:|---:|---:|']
    attrs=read(HERE/'stage_attribution.json')['rows']
    for h in p['horizons']:
        for policy in ['blend','tilt']:
            r=case(h,policy,'standard','gross','last')
            values=[]
            for stage in ['trend','range','risk']:
                a=next((a for a in attrs if a['key']==r['key'] and a['state']==stage),None)
                values.append(f"{pct(a['conditional_growth'])}/{a['sessions']}" if a else 'UNKNOWN')
            lines.append(f'|{h}|{policy}|'+ '|'.join(values)+'|')
    focus_stage=pd.DataFrame([a for a in attrs if a['group']=='primary' and a['horizon']==63 and a['halt']=='last' and a['policy'] in ['blend','tilt']])
    focus_stage['mean_log_bps']=focus_stage.log_contribution/focus_stage.sessions*10000
    focus_stage.to_csv(HERE/'stage63_costs.csv',index=False)
    lines+=['','63 日组合在上涨标签日期的净贡献为负，阶段倾斜并未在所有成本/应收情景修复这一点。'
        '风险标签占970日，上涨295日、震荡147日，不能直接用累计贡献判断单位时间效率。以下改用每个阶段的平均日 log 净收益（bp），仍只是条件归因。','',
        '|方法|费用|应收|上涨日均 log bp|震荡日均 log bp|风险日均 log bp|','|---|---|---|---:|---:|---:|']
    for policy in ['blend','tilt']:
        for cost in p['costs']:
            for claim in p['claim_cases']:
                group=focus_stage[(focus_stage.policy==policy)&(focus_stage.cost==cost)&(focus_stage.claim==claim)]
                values=[f"{group.loc[group.state==state,'mean_log_bps'].iloc[0]:.3f}" if len(group) else 'UNKNOWN' for state in ['trend','range','risk']]
                lines.append(f'|{policy}|{cost}|{claim}|'+ '|'.join(values)+'|')
    lines+=['','## 原生因子检验','',
        '|预测周期|因子/组合|Rank IC|IR|正 IC 比例|非重叠观测|', '|---|---|---:|---:|---:|---:|']
    for h in p['horizons']:
        for policy in p['policies']:
            r=next(r['result'] for r in diagnostic if (r['horizon'],r['offset'],r['slice'],r['factor'])==(h,0,'all',policy))
            lines.append(f"|{h}|{policy}|{r.get('ic_mean',0):.4f}|{r.get('ir',0):.4f}|{pct(r.get('ic_positive_ratio',0))}|{r.get('ic_count',0)}|")
    lines+=['',f"本轮 {len(tests)} 项 IC 检验的补充 t/BH 检查在 5% 下通过 {fdr.n_rejected} 项；"
        f"与上轮 1,680 项合并的 {len(combined)} 项家族通过 {joint.n_rejected} 项。"
        '这些检验依赖独立性/相关性假设，不保证真实 FDR，也没有消除先前候选选择和历史重放的偏差。'
        '原生 G1–G5 分组诊断、两偏移和训练/重放/阶段切片完整保留在 factor_summary.csv；不是交易成本后账户收益。','',
        '## 失败与工程验证','',
        f"正式账户核对 {e['equity_rows']:,} 行净值、{e['fills_checked']:,} 笔成交及 {e['target_cells_checked']:,} 个目标权重单元；"
        '130 项相关测试通过；另有166项基础引擎/跨市场回归通过、1项跳过。四组63日等权/旧horizon账户的完整目标与净值路径也逐项一致。未来行情/阶段扰动未改变历史信号前缀。每个成功账户读回实际 SQLite initial bench，失败账户没有 bench。','',
        '首次技术预检在发现 ETF 控制引用了不存在的分数字段后中止：保留 accounts_v1 和早期回执，修正该字段及文件根分隔符后，'
        '完整正式流程为 accounts_v2。这不改变股票信号、费用或经济输入；早期成功/部分运行不计入正式229项。','',
        '主要正式失败原因：','']
    for reason,count in reasons.items():lines.append(f'- {count} 项：`{reason}`')
    lines+=['','若容量/停牌检查之后暴露红股、实物分派或其他证据缺口，这些为新的未解决原因。'
        '不删除这些股票、不修改旧失败、不使用失败期间局部净值替代完整收益。UNKNOWN 不是已证明的零收益或亏损。','',
        '## 来源、复现与边界','',
        '[碧桂园 2024-04-02 停牌公告](https://countrygarden.com.cn/upload/file/2024-04-02/1c075973-dcaf-4d47-ae13-44346f057e5e.pdf)；'
        '[2025-01-21 复牌公告](https://www1.hkexnews.hk/listedco/listconews/sehk/2025/0121/2025012100057.pdf)。'
        '公告日按交易开始前已观察到停牌/复牌的日频信息边界处理，未把公告当作提前预测信号。'
        '50只历史队列、腾讯主报价、Yahoo事件对照、经济回报指数及历史整手限制沿用上轮冻结来源，未新增合成报价。','',
        'Vibe-Trading0.1.18 的原生 Registry/factor_analysis 和假设/配置/SignalEngine/backtest/link/实际bench链为主要证据。'
        'BaseEngine 的约束计划钩子和原生HK现金账户部分成交/停牌处理是明确标注的本地扩展；账本脚本只复核原生成交。'
        '容量限制不等于证明历史订单簿可以成交，停牌估值不等于认证公允价值；应收到账、历史整手及既有公司行动缺口仍限制结论。'
        '没有部署资格结论，也不修改任何模拟/实盘服务。','',
        '重检现有工件：运行 verify.py、verify_halt_stress.py、check_native_regression.py，最后运行 report.py；正式工具回执、配置、执行状态与实际bench位于 runtime/accounts_v2。'
        '新研究必须另建目录和冻结协议，不覆盖已存在的正式运行目录。源代码快照、输入和工件哈希随证据封存。','',
        '[协议](protocol.json) · [完整账户](results.json) · [指标](account_summary.csv) · [阶段归因](stage_attribution.csv) · '
        '[因子及分组](factor_summary.csv) · [旧UNKNOWN对应](repair_summary.json) · [逐账户映射](repair_map.csv) · [数据质量](data_quality.json) · '
        '[核验](diagnostic_verification.json) · [多重检验](selection_risk.json) · [生命周期](lifecycle.json)','']
    (HERE/'README.md').write_text('\n'.join(lines))
    stress_store=SqliteStrategyStore(db_path=HERE/'runtime/accounts_halt_stress/strategy_store.db')
    stress_hyp=HypothesisRegistry(path=HERE/'runtime/accounts_halt_stress/hypotheses.json')
    for r in stress['accounts']:
        status=ArtifactStatus.BENCHING if r['complete'] and r['sharpe']>.5 and r['max_drawdown']>-.30 else ArtifactStatus.DISABLED
        stress_store.update_status(r['artifact_id'],status,reason='Suspension valuation sensitivity only; no deployment qualification')
        stress_hyp.update(r['hypothesis_id'],status='testing' if status==ArtifactStatus.BENCHING else 'rejected',
                          invalidation_notes='Supplemental zero-mark replay; not independent evidence or deployment')
    copied=sqlite3.connect(HERE/'runtime/halt_stress_store_snapshot.db');stress_store._conn.backup(copied)
    copied.execute('PRAGMA journal_mode=DELETE');copied.close()
    snapshot=HERE/'runtime/strategy_store_snapshot.db'
    copied=sqlite3.connect(snapshot);store._conn.backup(copied);copied.execute('PRAGMA journal_mode=DELETE');copied.close()
    bindings={**read(HERE/'prepared.json')['source_hashes'],**read(HERE/'runtime/accounts_v2/manifest.json')['source_hashes'],**read(HERE/'runtime/accounts_halt_stress/manifest.json')['source_hashes']}
    for file,digest in bindings.items():
        assert sha(file)==digest,file
        target=HERE/'runtime/source_snapshot'/Path(file).relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():shutil.copyfile(file,target)
        assert sha(target)==digest
    files={}
    for r in rows+stress['accounts']:
        run=Path(r['run_dir'])
        for f in run.rglob('*'):
            if f.is_file() and (f.parent.name!='artifacts' or not f.name.startswith('ohlcv_')):files[str(f.relative_to(HERE))]=sha(f)
    for r in diagnostic:
        if r['result']['status']=='ok':
            for name in r['result']['files']:
                f=Path(r['result']['output_dir'])/name;files[str(f.relative_to(HERE))]=sha(f)
    save(HERE/'native_artifact_seal.json',{'files':files,'source_snapshot':bindings,'store_snapshot_sha256':sha(snapshot),
        'hypotheses_sha256':sha(HERE/'runtime/accounts_v2/hypotheses.json'),
        'halt_stress_store_sha256':sha(HERE/'runtime/halt_stress_store_snapshot.db'),
        'halt_stress_hypotheses_sha256':sha(HERE/'runtime/accounts_halt_stress/hypotheses.json')})
    save(HERE/'completion.json',{'native_attempts':229,'complete':e['completed'],'unknown':e['unknown'],'native_bench_rows':e['actual_bench_rows'],
        'primary_attempts':160,'primary_complete':sum(r['complete'] for r in main_rows),'repair':repair_summary,
        'halt_stress_attempts':9,'halt_stress_complete':stress['completed'],'halt_stress_unknown':stress['unknown'],
        'combined_native_attempts':238,'combined_complete':e['completed']+stress['completed'],'combined_unknown':e['unknown']+stress['unknown'],
        'factor_calls':280,'tests_passed':296,'tests_skipped':1,'independent_oos':False,'deployed':False,'orders_submitted':0})
    save(HERE/'evidence_seal.json',{'files':{str(f.relative_to(ROOT)):sha(f) for f in HERE.iterdir() if f.is_file() and f.suffix!='.log' and f.name!='evidence_seal.json'},
        'raw_sources':{str(f.relative_to(ROOT)):sha(f) for f in (HERE/'sources').iterdir() if f.is_file()},
        'native_manifest_sha256':sha(HERE/'runtime/accounts_v2/manifest.json')})


if __name__=='__main__':main()
