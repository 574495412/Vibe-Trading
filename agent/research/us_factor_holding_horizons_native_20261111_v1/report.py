"""Render inspectable horizon evidence and correct the prior unit interpretation."""
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,ROOT,read,save,sha


def main():
    p=read(HERE/'protocol.json');r=read(HERE/'results.json')
    save(HERE/'correction_notice.json',dict(previous_claim='125-140 calendar days of average closed-trade holding',correction='The native legacy avg_holding_days field is an average of holding_bars. It is not a calendar-day statistic.',
        affected_prior_document=p['inputs']['old_report_correction'],prior_artifacts_preserved=True,
        new_fields={'avg_holding_bars':'Explicit alias for legacy averaged weighted holding bars','avg_holding_calendar_days':'Unweighted average elapsed24h days from each TradeRecord first entry to exit; scale-ins retain first entry, partial exits count separately','holding_calendar_count':'Valid nonnegative entry/exit clock-pair count'},
        native_owner=str(ROOT/'agent/backtest/metrics.py'),native_owner_sha256=sha(ROOT/'agent/backtest/metrics.py'),financial_inputs_or_returns_changed=False))
    fig,axes=plt.subplots(1,2,figsize=(11,5),sharey=True)
    for ax,cohort,title in zip(axes,['early','later'],['2021 - 2022','Jan 2023 - Sep 2026']):
        values=[next(a for a in r['horizon_summary'] if a['cohort']==cohort and a['score']=='full' and a['horizon']==h) for h in [1,3,6]]
        mean=np.array([a['pooled_descriptive_IC'] for a in values]);lo=np.array([a['phase_IC_min'] for a in values]);hi=np.array([a['phase_IC_max'] for a in values])
        ax.errorbar([0,1,2],mean,yerr=[np.maximum(0,mean-lo),np.maximum(0,hi-mean)],fmt='o-',color='#216d85',capsize=7,label='Fixed-phase IC range; pooled mean is descriptive')
        phase0=[next(a for a in r['phases'] if a['cohort']==cohort and a['score']=='full' and a['horizon']==h and a['phase']==0) for h in [1,3,6]]
        ax.scatter([0,1,2],[a['IC'] for a in phase0],color='#bc6d28',marker='D',s=38,label='Prespecified phase0')
        for x,a in enumerate(values):
            n=[b['observations'] for b in r['phases'] if b['cohort']==cohort and b['score']=='full' and b['horizon']==a['horizon']]
            ax.text(x,-.108,f'nonoverlap n={min(n)}' if min(n)==max(n) else f'nonoverlap n={min(n)}-{max(n)}',ha='center',fontsize=8)
        ax.axhline(0,color='#777',lw=.7);ax.axhline(.03,color='#888',ls='--',lw=.8)
        ax.set_xticks([0,1,2],['1 month','3 months','6 months']);ax.set_title(title,loc='left');ax.grid(axis='y',alpha=.2);ax.set_ylim(-.12,.13);ax.set_xlim(-.3,2.3)
    axes[0].set_ylabel('Rank IC (original full blend)');axes[0].legend(frameon=False,fontsize=7,loc='upper left')
    fig.suptitle('Holding-horizon diagnosis | no new strategy return claim',x=.07,ha='left')
    fig.text(.07,.02,'All fixed phases retained. Multi-month pooled observations overlap and are not independent. No grouped-curve CAGR is reported.',fontsize=8)
    fig.tight_layout(rect=(0,.045,1,.94));fig.savefig(HERE/'horizon_diagnostics.png',dpi=160);plt.close(fig)
    lines=['# 原三因子持有周期核对：没有稳定跨窗口的长周期结论','', '本轮仅诊断原三因子的预测周期，并增加明确的持有时间报告字段。没有新策略、权重、股票池、换仓规则或数据下载；上一轮Alpha158失败记录保持原样。','', '先更正上一轮解释：`avg_holding_days`是历史兼容字段，实际来自平均持有bar数。125–140不是日历日。原字段保留，新增`avg_holding_bars`、`avg_holding_calendar_days`和`holding_calendar_count`。日历指标按每个完成TradeRecord的首次开仓到退出时间计算；原生加仓保留首次时钟，bar年龄可以按开仓数量加权，部分减仓各计一条，二者不能互换。','', '|窗口／成本|旧字段及明确bar字段|首次开仓时钟平均日历日|连续正持仓区段中位日历日|','|---|---:|---:|---:|']
    for a in r['holding']:lines.append(f"|{a['cohort']}/{a['cost']}|{a['native_weighted_holding_bars']:.1f}|{a['native_first_entry_calendar_days']:.2f}|{a['median_presence_calendar_days']:.0f}|")
    lines+=['','连续正持仓区段从日终原生positions逐日读取，不是另一套账户模拟，也不是每一股的持有年龄。','', '原标签为次月条件化发行商参考收益。3、6个月标签严格复合连续月标签，缺一月则未知，排除尚未成熟的最后H−1个决策，前期不借后期数据延长标签。每个H月周期分H个固定起始组，各组内部前瞻收益区间互不重叠。120次原生factor_analysis均单独按组执行，不把重叠多月收益逐月复利；分组净值属于毛预测诊断，不能当成真实策略收益。','', '|窗口|标签|事前固定第0组IC|IR|正IC比例|非重叠样本数|全部组IC范围|','|---|---:|---:|---:|---:|---:|---:|']
    for c in ['early','later']:
        for h in [1,3,6]:
            a=next(x for x in r['phases'] if x['cohort']==c and x['horizon']==h and x['score']=='full' and x['phase']==0)
            s=next(x for x in r['horizon_summary'] if x['cohort']==c and x['horizon']==h and x['score']=='full')
            lines.append(f"|{c}|{h}个月|{a['IC']:.6f}|{a['IR']:.4f}|{a['positive_ratio']:.2%}|{a['observations']}|{s['phase_IC_min']:.6f}至{s['phase_IC_max']:.6f}|")
    lines+=['', '后期6个月预测在全部固定组均为正IC，但每组仅6–7个时间样本；前期6个月只有3–4个，组间方向不稳定。长周期不足以解释为跨窗口有效。预测准入仍要求IC>0.03、IR>0.5、正IC比例>55%，本次另在事前规定每组至少12个非重叠样本、两个窗口及所有组同时满足；1、3、6个月均未通过。不能选择后期或最好起始组救回既有失败。','', '![固定组预测诊断](horizon_diagnostics.png)','', '分量诊断保留原动量、加速度、申报反应、价格组合、完整组合，并为F已知样本提供对应完整组合对照；缺失F不虚构为0。全部120条IC序列与分组曲线均独立复算。10项1个月原生IC及分组曲线与原归档在1e-12内一致。','', '4个实际原生账户／4条initial bench均是原组合复跑，六类成交／持仓／现金／行动文件逐字节一致，NAV、收益、回撤及所有旧指标列精确一致，仅新增3个持有时间报告列。新字段与实际交易CSV核对；不计为4个新Alpha。使用隔离hypothesis/config/SignalEngine/backtest/link/bench链，所有本地克隆随后停用。100项指标兼容、时间单位、标签成熟及非重叠边界测试通过。','', '限制：505只固定2020年末股票、已观察历史和条件化发行商标签，存在存活、版本、可用标签及股东权利口径限制；标签可能包含现金账户排除的价格调整。预测组与净收益、独立样本外和交易资格分开判断。无分红／事件补全、无订单或部署。','', '下一步应区分选股评分、实际持仓更新和结算约束：原生Top10每月最多主动替换1只，持仓生命周期并不等于次月标签。可另冻结“保持原评分，比较原更新与整组月度刷新，并分别关闭／启用已有有限结算重试”的原生对照；本轮尚未执行该实验，不改变既有失败标签。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    save(HERE/'next_research.json',dict(status='planned_not_executed',question='Can actual score freshness and native cash settlement explain the gap between monthly predictions and long position persistence?',
        proposed_native_controls=['OriginalTop10 dropout1 / retry0','OriginalTop10 dropout1 / inherited bounded retry','Full monthly Top10 refresh / retry0','Full monthly Top10 refresh / inherited bounded retry'],
        constraints='Freeze before new outcomes; same original3-factor scores, original505, costs, capital, periods, cash and native fees/lots. No score-weight or label rescue; not a new alpha. Do not simulate accounting externally.',new_data_required=False,production_eligible=False))
    print('REPORTED120 native diagnostics;4 unchanged controls;100 tests;duration correction preserved')

if __name__=='__main__':main()
