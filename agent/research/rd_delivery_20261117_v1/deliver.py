"""Source-backed delivery from closed native evidence; no new simulations."""
from pathlib import Path
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
import hashlib,json

HERE=Path(__file__).resolve().parent;STUDIES=HERE.parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')


def main():
    assert not(HERE/'evidence_manifest.json').exists()
    macro=STUDIES/'macro_news_account_readback_20261117_v1'
    gru=STUDIES/'qlib_gru_sequence_native_20261117_v1'
    naaim=STUDIES/'naaim_source_admission_native_20261117_v1'
    dependencies={}
    for folder in [macro,gru,naaim]:
        p=folder/'evidence_manifest.json';m=read(p)
        for name,h in m['files'].items():
            path=Path(name) if Path(name).is_absolute() else folder/name
            assert sha(path)==h,path
        dependencies[str(p)]=sha(p)
    v=read(macro/'verification.json');r=read(gru/'results.json');g=read(gru/'sequence_models_verification.json')
    terminal=read(gru/'terminal_state_readback.json');n=read(naaim/'results.json')
    assert v['completed_native_accounts']==v['actual_initial_benches']==122 and len(v['unknown_accounts'])==6
    assert r['status']=='predictive_rejection' and r['actual_accounts']==r['actual_benches']==0
    assert terminal['main_exit_code']==0 and g['primary_models_verified']==42
    assert not any(a['meets_50_25'] for a in v['accounts'])
    choices=[('原股票组合','macro_news_native_20261112_v1','baseline','研究基准'),
       ('FOMC事件','macro_news_native_20261112_v1','fomc','事件规则'),
       ('FOMC词典语调','fomc_lexicon_source_native_20261116_v1','tone_shift','新闻规则'),
       ('词典同掩码满仓对照','fomc_lexicon_source_native_20261116_v1','full_control','仓位/可用性对照'),
       ('日历满仓对照','markov_regime_source_native_20261116_v3','calendar_full','日历/仓位对照'),
       ('EPU新闻不确定性','us_epu_vintage_native_20261112_v1','epu_switch','新闻风险状态'),
       ('GPR地缘风险','us_gpr_vintage_native_20261113_v1','gpr_switch','新闻风险状态'),
       ('公告FinBERT语调','company_finbert_text_native_20261112_v1','text_blend','公司文本规则'),
       ('实时Sahm预警','sahm_vintage_native_20261117_v1','sahm_switch','宏观状态'),
       ('CFTC持仓','cftc_positioning_native_20261117_v1','cot_switch','持仓状态')]
    table=[]
    for label,study,policy,role in choices:
        rows={a['cost']:a for a in v['accounts'] if a['study']==study and a['policy']==policy}
        assert set(rows)=={'standard','stress'}
        table.append(dict(label=label,role=role,standard=rows['standard'],stress=rows['stress']))
    stamp=datetime.now(timezone.utc);local=stamp.astimezone(ZoneInfo('Asia/Shanghai'))
    lines=[f'# 研发结果交付：{local:%Y-%m-%d %H:%M}（北京时间）','',
       '**结论：本批尚未验证出扣费日历年化≥50%、最大回撤≤25%的新策略。原组合继续作为研究基准；GRU已被完整预测检验淘汰。**','',
       '本次重新读取19批、128次已有原生账户尝试：122个完整账户和122条实际SQLite初始bench，6次UNKNOWN保留。'
       '其中包含基准、仓位、缺失掩码和日历对照，不能视为122个独立策略。新增GRU完成42次真实重训及6次原生因子分析，'
       '没有通过预测准入，因此本批新增资金回测／bench为0。','',
       '## 已核验收益','',
       '统一展示USD10000、2023-04-03至2026-09-30、877个NAV日、固定美国495股及原执行继承代码、整数股现金、无杠杆、'
       '排除现金分红。标准佣金0.3%／最低USD1、滑点0.1%；压力场景全部双倍。表中日历、仓位及可用性控制不同，分别标注用途，'
       '原始逐账户配置和对照保留，不能把控制收益当作新增信息贡献。','',
       '| 规则 | 用途 | 标准扣费年化 | 最大回撤 | 双倍成本年化 | 最大回撤 |',
       '|---|---|---:|---:|---:|---:|']
    for a in table:
        x,y=a['standard'],a['stress'];lines.append(f"| {a['label']} | {a['role']} | {x['calendar_cagr']:.2%} | {-x['max_drawdown']:.2%} | {y['calendar_cagr']:.2%} | {-y['max_drawdown']:.2%} |")
    lines+=['',
       'FOMC词典规则高于原组合，但低于其同掩码满仓对照，新增新闻信息贡献尚未证明。日历满仓对照40.38%／21.64%是本次复核账户中'
       '回撤约束内最高的标准收益读数，属于该批日历与仓位合同的控制账户，不能冒充新因子突破；也仍未达到50%目标。','',
       '## 本轮新增模型的明确结果','',
       '| GRU预测范围 | IC均值 | IR | 正IC比例 | 有效交易日 |','|---|---:|---:|---:|---:|']
    for key,label in [('all','完整窗口'),('first_half','前半'),('second_half','后半')]:
        s=r['summaries'][key];lines.append(f"| {label} | {s['ic_mean']:.6f} | {s['ir']:.4f} | {s['ic_positive_ratio']:.2%} | {s['ic_count']} |")
    lines+=['',
       '冻结门槛为完整窗口及两半都满足IC>0.03、IR>0.5、正IC比例>55%。GRU未通过，停止条件账户准入，'
       '不改符号、窗口、字段或费用挽救。它使用20项价量特征和20实际日序列，未声称新闻文本已进入该模型。','',
       f"原生流程完成42次月度重训、877个逐日预测、6次factor_analysis；独立源网络核对{g['prediction_cells']}个股票预测，最大误差0。"
       '另外直接执行固定Qlib源码做一次完整规模复现，13轮损失和41537个参数逐位一致。首／中两个预选锚点完成46次原生分区输入回放和884个预测日比较。'
       '这些支持实现与因果时钟，不能代替资金收益；该模型账户年化和回撤均为null。','',
       '实现检查12项通过，预计算分数的原生执行适配另有17项通过；实际持仓、下一交易日执行、T+1及未来扰动均检查。'
       '没有新增独立账户模拟器，没有用注册记录或分组指数冒充资金账户。','',
       '## 数据补充与当前决策','',
       '宏观／新闻已有FOMC、通胀/就业、EPU、GPR、Sahm、公告文本及CFTC等实际研究。'
       'CPI同一提供者公布前预期目前27/42个月，未过32个月门槛；NAAIM公开表131周，即使零公布延迟也最多覆盖31/42个月，'
       '未过36个月门槛，且历史公布时钟未核实。两者都未强行填缺失、缩短窗口或计入收益。','',
       '当前决策：保留原基准与全部失败，GRU退出候选；FOMC语调仅保留为待验证的风险预算思路。'
       '后续研发优先补能进入原生账户验证的独立信息，不再把模型替换或增加特征数量当作收益进展。'
       '50%／25%仍是研究验收目标，当前窗口已重复观察，未获独立样本外或生产准入。没有订单、部署或运行服务变更。','',
       f"[逐账户新鲜复核]({macro/'verification.json'}) · [GRU完整结果]({gru/'README.md'}) · [GRU关闭证据]({gru/'evidence_manifest.json'})"
       f" · [NAAIM来源核查]({naaim/'README.md'})"]
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    save(HERE/'results.json',dict(delivered_at=stamp.isoformat(),target=dict(calendar_CAGR_min=.5,maximum_drawdown_floor=-.25),
        target_reached=False,goal_complete=False,existing_native_accounts_rechecked=122,existing_actual_initial_benches=122,
        old_UNKNOWNs_preserved=6,new_GRU_primary_fits=42,new_GRU_FA_calls=6,new_research_accounts=0,new_research_benches=0,
        GRU_summaries=r['summaries'],table=table,closed_source_manifests=dependencies,independent_OOS=False))
    files={str(p.relative_to(HERE)):sha(p) for p in HERE.iterdir() if p.is_file() and p.name!='evidence_manifest.json'}
    save(HERE/'evidence_manifest.json',dict(delivered_at=stamp.isoformat(),files=files,closed_source_manifests=dependencies,
        target_reached=False,goal_complete=False,new_accounts=0,new_benches=0))
    print('DELIVERED_NATIVE_RESEARCH_RESULTS',sha(HERE/'evidence_manifest.json'),flush=True)

if __name__=='__main__':main()
