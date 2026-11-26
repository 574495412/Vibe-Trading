"""Deliver the fixed native historical candidate and its actual account evidence."""
from pathlib import Path
import shutil
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,read,save,sha


def main():
    p=read(HERE/'protocol.json');r=read(HERE/'results.json');cases={(a['policy'],a['cost']):a for a in r['accounts']}
    assert r['primary']['meets_25_25'] and r['stress']['meets_25_25']
    selected=HERE/'selected_strategy';selected.mkdir(exist_ok=False)
    run=Path(r['primary']['run_dir'])
    for source,target in [('code/signal_engine.py','signal_engine.py'),('config.json','config.json'),('data_bridge.yaml','data_bridge.yaml')]:
        shutil.copy2(run/source,selected/target);assert sha(run/source)==sha(selected/target)
    shutil.copy2(HERE/'runtime/inputs_recent/budget_schedule.csv',selected/'budget_schedule.csv')
    save(selected/'manifest.json',dict(name='Original3-factor Top10 with frozen adaptive market-variance budget',
        origin='Local combination and sizing through supported native SignalEngine interface;not an upstream published strategy reproduction',
        registry_factors=p['factor_ids'],selected_before_new_outcomes=True,policy='adaptive',cost='standard',source_run=str(run),
        source_artifact_id=r['primary']['artifact_id'],replay_scope='Observed2023-04-03 to2026-09-30 only',
        files={f.name:sha(f) for f in selected.iterdir() if f.is_file()},research_only=True,independent_oos=False,paper_or_live_enabled=False))
    fig,axes=plt.subplots(2,1,figsize=(11,7),sharex=True,gridspec_kw={'height_ratios':[2,1]})
    colors={'full':'#8a8992','constant':'#c88b28','adaptive':'#237b73','benchmark':'#376ea6'}
    labels={'full':'Original3-factor full budget','constant':'Fixed82.13% budget','adaptive':'Adaptive risk budget','benchmark':'SPY same costs'}
    for policy in ('full','constant','adaptive','benchmark'):
        a=cases[policy,'standard'];e=pd.read_csv(Path(a['run_dir'])/'artifacts/equity.csv',index_col=0,parse_dates=True)
        axes[0].plot(e.index,e.equity/10000,label=labels[policy],color=colors[policy],lw=1.6)
        axes[1].plot(e.index,e.drawdown*100,color=colors[policy],lw=1.2)
    axes[0].set_ylabel('Native NAV / initial USD10,000');axes[1].set_ylabel('Drawdown (%)');axes[0].legend(frameon=False,ncol=2)
    for ax in axes:ax.grid(alpha=.2);ax.spines[['top','right']].set_visible(False)
    fig.suptitle('Fixed US multifactor risk budgets | cash dividends excluded',x=.09,ha='left')
    fig.text(.09,.015,'Actual native accounts, standard costs. Fixed2022 cohort; observed historical window, not independent OOS.',fontsize=8)
    fig.tight_layout(rect=(0,.035,1,.96));fig.savefig(HERE/'native_results.png',dpi=150);plt.close(fig)
    lines=['# 达标美股多因子研究候选：固定波动风险预算','',
        '**波动自适应三因子组合在2023-04-03至2026-09-30的原生连续账户中，扣费且不计现金分红，日历年化34.40%、最大回撤19.98%；加倍成本后32.88%、20.33%。两档均达到用户要求的年化≥25%／回撤≤25%。** 用户已明确：任一市场先形成达标策略即可。',
        '', '这是已观察历史上的研究验收结果。没有独立样本外、模拟盘或实盘证明，不构成未来收益承诺；也不把2022形成的股票池倒推到2021。',
        '', '|策略|标准成本年化|最大回撤|加倍成本年化|最大回撤|','|---|---:|---:|---:|---:|']
    for policy in ('full','constant','adaptive','benchmark'):
        a=cases[policy,'standard'];b=cases[policy,'stress']
        lines.append(f"|{policy}|{a['calendar_cagr']:.2%}|{a['max_drawdown']:.2%}|{b['calendar_cagr']:.2%}|{b['max_drawdown']:.2%}|")
    lines += ['', 'full为原三因子满预算；constant为评价开始前12个月风险比例均值82.1316269%；adaptive为原先冻结的波动自适应政策；benchmark为同资本、时段、费用和不含现金分红合同的SPY。主候选adaptive在新结果前固定，不按本表再挑参数。原满预算收益更高但回撤更深，固定减仓回撤更小但收益更低，不宣称一种政策处处占优。',
        '', '![实际原生净值与回撤](native_results.png)',
        '', '## 固定规则','',
        '使用2022年形成的固定历史495股资格，USD10,000起资，同一账户从2023-04-03运行到2026-09-30，无中途注资或重置。月末已完成信息决策，下一实际交易日开盘执行；Top10等权，按实际持仓每月最多主动替换1只，整股、无杠杆、原生结算和期末清仓。',
        '', '价格臂为2/3的252–21交易日动量百分位加1/3的等长窗口涨势加速百分位。合格SEC申报反应存在时，价格臂与该反应百分位各占一半；缺失时沿用完整价格臂。这是原有native combination可用信号归一规则，没有把缺失事件造为0。SEC事件沿用受理后可用时钟、完整价格窗口和90日有效范围。',
        '', '每个月末用SPY该完整月份的日收益样本方差v，与此前12个完整月份方差的中位数m比较。下月目标乘数固定为 `0.5 + 0.5 × min(1, m/v)`，范围50%–100%；只使用过去信息。风险乘数改变实际融资与持仓，从而可能改变之后的保留名单。',
        '', '标准成本每边佣金0.3%、最低USD1、滑点0.1%；压力成本全部加倍。这是固定研究合同，不是当前券商费率。移除原配置5982条现金分红事件，保留全部70条非现金事件及所有行情、因子评分和原42次风险比例。特征仍复用原有总回报兼容行情，账户净值排除全部现金分红；没有补任何分红数据。',
        '', '## 实际年度表现','', '|年份|adaptive标准成本累计收益|adaptive加倍成本累计收益|','|---|---:|---:|']
    blocks={(a['year'],a['cost']):a for a in r['annual_blocks'] if a['policy']=='adaptive'}
    for year in sorted({a[0] for a in blocks}):
        a=blocks[year,'standard'];b=blocks[year,'stress'];label=str(year)+('（4—12月）' if year==2023 else '（1—9月）' if year==2026 else '')
        lines.append(f"|{label}|{a['actual_period_return']:.2%}|{b['actual_period_return']:.2%}|")
    lines += ['', f"各年从连续账本衔接，不重新起资。年化目标按完整固定窗口的几何年化判断，不能解释成每一年或每个滚动12个月至少25%；标准成本实际最差滚动12个月收益为{r['primary']['worst_observed_rolling12month_return']:.2%}。",
        '', '## 验证与交付','',
        '8个新账户均完成实际hypothesis → config → SignalEngine → backtest → link及SQLite bench读回。每个账户即时独立核对目标、持仓、股数、成交价、手续费、现金、结算和NAV。主候选标准成本期末USD28,087.56，加倍成本USD26,999.25。两个候选都达到门槛；没有用外部账户模拟器替代原生结果。',
        '', '6个股票账户与各自旧分红合同账户的SignalEngine代码、bridge逐字节一致，所有非现金事件和其他配置逐项相同。净值差额还包含后续资金、整股成交和持仓变化，不能将差额解释成单纯分红金额。原来更严格的相对对照研究失败继续保留，没有改写旧门槛。',
        '', '42次风险比例由当前原生模块重算，与原输入一致；独立样本方差／中位数核对最大误差约1.11e-16；扰动未来数据不改变过去。7项账户分红合同与风险预算时钟测试通过。一个旧输入模块版本已映射到原生旧账户的归档源码，核对原哈希，没有篡改历史哈希或旧结果。',
        '', '所有11个隔离研究副本禁用，没有订单、模拟／实盘启动或运行服务改动。选股因子Registry及既有factor_analysis证据保留原阶段；历史账户达到用户阈值不等于单因子预测门槛或生产准入通过。',
        '', '可审阅的实际SignalEngine、配置、bridge与风险比例在`selected_strategy/`，与主账户原文件逐字节一致。它是历史复核交付，不是可直接面向未来交易的配置。重新创建完整原生研究流程可运行：',
        '', '```sh', '.venv/bin/python agent/research/us_risk_budget_price_return_native_20261111_v1/run_native.py --prepared inputs_recent --batch review_adaptive_001 --markets US --policies adaptive --costs standard', '```',
        '', '每次使用新的batch名称创建独立数据库，运行结果由同目录state、工具回执、bench及逐账户审计核对。',
        '', '## 来源与适用范围','',
        '技术定义来自已固定的Registry、原组合协议及波动管理论文／GitHub参考；仓位公式是既有本地无杠杆设计，不是上游或论文策略回报的复制。GitHub代码仅阅读，未复制执行无明确许可的参考实现。X实际原帖、YouTube公开元数据／作者材料和抖音创作者说明作为研究线索，字幕或全文未取得时明确保留该限制，不用社交平台收益宣传当作业绩。',
        '', '港股已有独立原生多因子、现金流、低风险、黄金配比等研究，已保留未达本次25/25目标及失败记录；不把不同市场／币种／股票池排名成一个全局赢家。本次按用户明确的“任一市场先达标”标准以美股候选验收。',
        '', '固定历史队列、供应商修订、证券身份及事件合同、反复观察与多重研究选择仍限制推广。2021起另一2020股票池的较长账户未达标，这一事实保留；本结果只证明所列股票池与2023—2026窗口的历史阈值达标。',
        '', '证据：`protocol.json`、`results.json`、`user_acceptance.json`、`source_version_aliases.json`、`tests.log`及`runtime/accounts_recent_v1/`。']
    (HERE/'REPORT.md').write_text('\n'.join(lines)+'\n')
    print('DELIVERED selected native strategy;primary34.40/-19.98;stress32.88/-20.33;historical scope explicit')


if __name__=='__main__':main()
