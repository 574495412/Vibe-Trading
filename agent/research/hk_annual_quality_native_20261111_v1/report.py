"""Publish final historical evidence and file seal after native completion."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

from common import HERE, ROOT, read, save, sha

LABELS={'momentum':'纯动量', 'momentum_roa':'动量＋ROA',
        'momentum_roa_investment':'动量＋ROA＋低资产增长','benchmark':'2800.HK'}
FINANCE=['equity.csv','fills.jsonl','trades.csv','positions.csv','cash_account_journal.json',
         'corporate_action_journal.json','timed_dividend_claims.json','timed_dividend_journal.json']


def main():
    result=read(HERE/'runtime/accounts_v1/verified.json');rows=result['accounts']
    assert result['all_complete'] and result['actual_benches']==16 and not result['failures']
    out=HERE/'runtime/accounts_v1';screen=read(HERE/'screen_summary.json');source=read(HERE/'source_admission.json')
    uncertainty=read(HERE/'uncertainty.json');gates=read(HERE/'gates.json');parity=[]
    for policy in LABELS:
        for cost in ['standard','stress']:
            a=next(r for r in rows if r['policy']==policy and r['cost']==cost and r['claim']=='gross')
            b=next(r for r in rows if r['policy']==policy and r['cost']==cost and r['claim']=='zero')
            for file in FINANCE:
                left=Path(a['run_dir'])/'artifacts'/file;right=Path(b['run_dir'])/'artifacts'/file
                assert left.read_bytes()==right.read_bytes()
                parity.append(dict(scope='gross_zero',key=a['key'],file=file,left=str(left),right=str(right),sha256=sha(left)))
    old=read(HERE.parent/'intraday_momentum_native_20261111_v1/runtime/accounts_v1/accounts.json')
    for a in rows:
        if a['policy']!='momentum':continue
        b=next(r for r in old if r['market']=='HK' and r['policy']=='momentum' and r['cost']==a['cost'] and r['claim']==a['claim'])
        for file in FINANCE:
            left=Path(a['run_dir'])/'artifacts'/file;right=Path(b['run_dir'])/'artifacts'/file
            assert left.read_bytes()==right.read_bytes()
            parity.append(dict(scope='previous_momentum_control',key=a['key'],file=file,left=str(left),right=str(right),sha256=sha(left)))
    assert len(parity)==96;save(HERE/'financial_parity.json',dict(checks=parity,gross_zero_files=64,previous_control_files=32))
    groups=[]
    for r in screen['results']:
        frame=pd.read_csv(Path(r['result']['output_dir'])/'group_equity.csv',index_col=0)
        final=frame.iloc[-1].to_dict();values=np.array(list(final.values()))
        groups.append(dict(factor=r['factor'],split=r['split'],rows=len(frame),final=final,
                           increasing=bool(np.all(np.diff(values)>=-1e-12)),decreasing=bool(np.all(np.diff(values)<=1e-12)),
                           source_path=str(Path(r['result']['output_dir'])/'group_equity.csv'),
                           source_sha256=sha(Path(r['result']['output_dir'])/'group_equity.csv')))
    assert len(groups)==18;save(HERE/'group_evaluation.json',groups)
    primary=[r for r in uncertainty['results'] if r['primary']];assert len(primary)==8
    for candidate,gate in gates.items():
        intervals=[next(i for i in r['result']['intervals'] if i['family_size']==8) for r in primary if r['candidate']==candidate]
        gate['local_uncertainty_gate']=all(i['positive_lower_bound'] for i in intervals)
        gate['joint_promotion']=bool(gate['predictive_gate'] and gate['economic_gate'] and gate['local_uncertainty_gate'])
        assert not gate['joint_promotion'] and not gate['economic_gate']
    save(HERE/'gates.json',gates)
    # Keep source-vintage comparative revisions visible rather than rewriting
    # last year's historical financial values with a future restated value.
    statements=read(source['statements_path']);restatements=[]
    for symbol in sorted({r['symbol'] for r in statements}):
        annual=[r for r in statements if r['symbol']==symbol and r['classification']=='annual_financial']
        for end in sorted({r['period_end'] for r in annual}):
            current=max((r for r in annual if r['period_end']==end),key=lambda r:r['available_at'])
            previous_end=current['fields']['previous_total_assets']['end']
            older=[r for r in annual if r['period_end']==previous_end]
            if older:
                old_row=max(older,key=lambda r:r['available_at']);before=Decimal(old_row['fields']['total_assets']['display_value'].replace(',',''));after=Decimal(current['fields']['previous_total_assets']['display_value'].replace(',',''))
                if before!=after:restatements.append(dict(symbol=symbol,prior_period_end=previous_end,earlier_published_value=str(before),later_same_report_comparative=str(after),old_news_id=old_row['news_id'],new_news_id=current['news_id'],historical_input_not_backfilled=True))
    save(HERE/'comparative_revisions.json',restatements)
    with sqlite3.connect((out/'strategy_store.db').as_uri()+'?mode=ro&immutable=1',uri=True) as db:
        db.row_factory=sqlite3.Row
        statuses=dict(db.execute('select status,count(*) from artifacts group by status'))
        assert statuses=={'disabled':19}
        assert db.execute('select count(*) from bench_history').fetchone()[0]==16
        for row in rows:
            run=Path(row['run_dir']);assert read(run/'state.json')['status']=='success'
            bench=db.execute('select * from bench_history where artifact_id=?',[row['artifact_id']]).fetchone()
            assert bench['run_dir']==row['run_dir'] and abs(bench['annual_return']-row['native_annual_return'])<2e-6
            assert abs(bench['max_drawdown']-row['max_drawdown'])<2e-6
    hypotheses=read(out/'hypotheses.json');assert Counter(r['status'] for r in hypotheses)=={'exploring':8,'rejected':8}
    save(HERE/'results.json',dict(accounts=rows,gates=gates,primary_uncertainty=primary,verification=result,
                                independent_oos=False,production_eligible=False,broader_goal_complete=False))
    table=['| 策略 | 标准净年化 | 最大回撤 | 双倍成本净年化 | 最大回撤 |','|---|---:|---:|---:|---:|']
    for policy,label in LABELS.items():
        a=next(r for r in rows if r['policy']==policy and r['cost']=='standard' and r['claim']=='zero')
        b=next(r for r in rows if r['policy']==policy and r['cost']=='stress' and r['claim']=='zero')
        table.append(f"| {label} | {a['calendar_cagr']:.2%} | {a['max_drawdown']:.2%} | {b['calendar_cagr']:.2%} | {b['max_drawdown']:.2%} |")
    predictions=['| 信号 | 全期 IC / IR | 回放 IC / IR |','|---|---:|---:|']
    for name in ['raw_roa','raw_investment','momentum_roa','momentum_roa_investment']:
        a=next(r['result'] for r in screen['results'] if r['factor']==name and r['split']=='all')
        b=next(r['result'] for r in screen['results'] if r['factor']==name and r['split']=='replay')
        predictions.append(f"| {name} | {a['ic_mean']:+.6f} / {a['ir']:+.4f} | {b['ic_mean']:+.6f} / {b['ir']:+.4f} |")
    ci=['| 新组合 / 对照 | 成本 | 年化差与八项局部比较调整后的 95% 区间（百分点） |','|---|---|---:|']
    for r in primary:
        i=next(x for x in r['result']['intervals'] if x['family_size']==8)
        ci.append(f"| {LABELS[r['candidate']]} / {LABELS[r['control']]} | {r['cost']} | {100*r['result']['cagr_spread']:+.2f} [{100*i['cagr_spread_lower']:+.2f}, {100*i['cagr_spread_upper']:+.2f}] |")
    text='''# 港股年度盈利／投资：原生多因子研究

**完成 81 份公告补数、70 个公司年度的两项财务输入、18 次原生因子诊断及 16 个原生完整账户。两个固定组合均拒绝晋级。** 新数据没有带来更好的港股收益／回撤；保留负结果，不翻转 ROA 方向、不调权或删股救回表现。港美股较高收益／较好回撤的总目标仍未完成。

## 同合同账户

2021-01-04 至 2026-09-30，本金 HKD100,000，固定十股池；69 个真实月末收盘信号、下一 XHKG 交易日开盘。股票组合 Top3、80%目标预算、实际持仓 dropout、每次最多一次主动替换；ETF 100%、500 股整手。原生整手、T+2、前日量0.1%容量、股息／FX时钟、公司行动及期末清仓。标准综合费50bp／最低HKD15、滑点10bp；压力各项翻倍，是研究费用情景。

TABLE

年化按365.25／实际日历跨度，回撤含初始资本；原生252-bar年化与实际bench值另存，不混用。M/Q/I共同合格池每月9–10只，共666个股票月份。两个财务输入本身的690个“月末×股票”单元均完整；共同池变化来自已冻结价格／行动资格。

动量＋ROA及三因子在标准成本下相对动量分别损失约8.35、3.21个百分点年化，回撤也更大；双倍成本同样落后。2024年起回放收益：两组合标准为2.22%、26.25%，压力为−1.22%、14.01%；动量41.48%／35.38%，2800.HK54.64%／54.26%。该回放已被观察，不称独立样本外。

目标80%不等于实际敞口：ROA双因子标准／压力平均股票敞口27.80%／25.94%，三因子36.21%／32.70%；资金、整手、结算与实际持仓路径共同影响收益。不是固定80%敞口的纯因子因果效应。32个动量控制财务文件与前批日内分量研究逐字节相同，基准路径未变；不能拿此前另一套全额目标换仓规则的结果直接排名。

## 财报内容与原生输入

从[港交所公开公告](https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=en)既有元数据取得81份原始PDF（约270.48MiB），固定HTTP身份、逐份请求、至少一秒间隔、无重试／身份轮换。78份为财务披露，覆盖2019–2025年度、十个发行人；另外3份为中国银行董事会决议，不虚构财务字段或年度。8组重复披露的数字相同，均保留各自实际发布时间，不算新增独立公司年度。

每份财务披露抽取合并税后利润（含非控制性权益）、当年合并资产与同份报表上年末比较资产，共234个字段；逐项绑定原件SHA、PDF页、金额行、年列、合并表头及币种／单位证据。156个比率由独立Fraction算术与原生Decimal输出核对。这里只审查相关财务表格，没有宣称审计或读完81份报告全文；原生read_document逐页回执及原图保留在runtime。

新模块 `agent/backtest/loaders/hk_annual_inputs.py` 是本地原生输入扩展，不是替代账户模拟器。复用Registry `fund_roa`（年合并净利润／年末资产）与 `fund_asset_growth`（负向资产增长排名），没有为相同公式造新因子。ROA采用既有年末资产约定，与[CFA平均资产定义](https://www.cfainstitute.org/sites/default/files/-/media/documents/support/programs/cfa/cfa_program_level_ii_financial_ratio_list.pdf)有区别；[Fidelity说明](https://www.fidelity.com/learning-center/trading-investing/fundamental-analysis/management-growth-ratios)也提示行业可比性。此十股池跨银行、保险、非金融，绝非行业中性盈利因子的验证。

表格核对保留了长和美元／港元并列、港交所流动／非流动／总额列、AIA2018比较期13个月及后续调整、保险会计重列和部分年份第三个资产日期列等区别。ROA只用当前完整年度合并利润；资产增长比较同一披露中的相邻年末，不把历史原值与后来重列比较数拼接。`comparative_revisions.json`展示后续比较资产与早年原披露的差异，旧年度时点不被未来数值回填。

可得性固定为HKEX精确公布时间加1小时；决策为真实XHKG收盘加15分钟，半日市也用实际收盘；财年结束超过550天失效。新财报缺字段不继续填旧值，同钟冲突保持未知。未来财报移除不改变2024年前输入。当前检索和PDF字节仍不等于历史分发版本、撤回／修订时钟或完整证券身份认证。

## 预测与分组结果

3项原始成分及3项排名／组合 × all/train/replay，共18次实际Registry/factor_analysis；IC序列独立SciPy核对，五组收益曲线全部读取并存于`group_evaluation.json`。69个相邻月末非重叠标签走原生dividend_holding_labels，训练36期、回放32期，跨切分的一期保留在all而不混入两段；前瞻周期与月度调仓分别记录。

PREDICTIONS

ROA双因子、三因子均未达到冻结的IC>0.03、IR>0.5、正IC比例>55%、至少12期及各切片要求。新成分与动量秩相关约−0.222／−0.195，ROA与投资约0.067；低相关不意味着有效。无成本标签分组不是可成交多空账户，负ROA结果不触发本批反向交易。

## 配对不确定性

实际原生净值69个月净收益包含初期及期末费用，调用原生`backtest.validation.paired_block_bootstrap`，主6月块、敏感性3/12月、每项100,000次、种子20261111；八项局部比较调整。没有校正全部历史搜索，也没有未来盈利概率解释。

INTERVALS

ROA双因子相对动量的主区间在两档成本下均为负；三因子区间跨零。两个候选的经济、预测及正向增益不确定性门槛均未通过，不获得paper/live准入。

## 原生执行、失败与封存

项目0.1.18、HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64加本地扩展，沿factor-research／multi-factor／strategy-dev-manager及实际Registry、combination、SignalEngine、backtest工具执行。假设→配置→受支持SignalEngine→原生回测→链接→SQLite bench完整落盘；本批16/16成功、16条真实bench，独立审计248,512个目标单元、748笔成交、22,592行净值，最大NAV／现金差异约8.73e-11／7.28e-11港元。没有把独立筛选账户注册为原生收益。

所有8对gross／zero账户的8类财务文件逐字节一致，共64项；另有32项前批动量控制对照，共96项。19项隔离研究登记全部disabled；8个候选成本／情景假设rejected，对照8个exploring；两个候选不是8个独立试验。腾讯未知实物配送未因本批成功自动解决，已有未知行动、股息税／到账／交付及容量边界继续保留。

71项测试通过（新港股输入50项、原有SEC年度输入21项）。首次路径所有者误名、read_document默认目录拒绝、草稿跨段引文被原生拒绝、复用统计适配器残留33月断言等记录均保留；修复只对齐实际模块、源引文和已冻结69月窗口，没有修改数值方向、参数或账户。原件、草稿v1/v2/v3、失败与成功目录均不覆盖。

本轮未新增可读X帖子、YouTube／抖音字幕，不声称完成新的全平台内容学习；此前来源及访问边界保持原记录。没有订单、部署、运行服务或模拟盘账户变更。固定十股、行业结构、历史版本与来源时钟、独立验证不足，港美股总目标继续保持未完成。

## 复查

[冻结规则](protocol.json) · [来源准入](source_admission.json) · [18项诊断](screen_summary.json) · [全部账户](results.json) · [门槛](gates.json) · [区间](uncertainty.json) · [财务对照](financial_parity.json) · [封存](completion.json)。原始资料、逐页回执、数据库、逐账户账簿和owner源码在ignored runtime保留，散列清单给出实际路径。

流程：freeze→capture→index/review→native source admission→prepare→run_native→verify→uncertainty→report。现有目录不可覆盖；重新研究应显式使用新批次并保留旧源。verify/report及统计脚本绑定本批路径，只用于复查本批，不能用相同路径覆盖另一实验。
'''
    (HERE/'README.md').write_text(text.replace('TABLE','\n'.join(table)).replace('PREDICTIONS','\n'.join(predictions)).replace('INTERVALS','\n'.join(ci)))
    files={str(p.relative_to(ROOT)):sha(p) for p in HERE.iterdir() if p.is_file() and p.name!='completion.json'}
    for p in [out/'verified.json',out/'accounts.json',out/'hypotheses.json',out/'strategy_store.db',out/'lifecycle_receipts.json',out/'batch_manifest.json']:
        files[str(p.relative_to(ROOT))]=sha(p)
    for row in rows:
        run=Path(row['run_dir'])
        for p in [run/'state.json',run/'config.json',run/'run_card.json',run/'bench_readback.json',run/'independent_selection_audit.json',*sorted((run/'artifacts').glob('*'))]:
            if p.is_file():files[str(p.relative_to(ROOT))]=sha(p)
    save(HERE/'completion.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),
        stage='completed_historical_experiment_both_candidates_rejected',
        source_documents=81,financial_disclosures=78,unique_issuer_years=70,
        native_factor_calls=18,native_accounts=16,actual_benches=16,
        rejected_hypotheses=8,disabled_artifacts=19,tests_passed=71,financial_byte_checks=96,
        source_admission_sha256=sha(HERE/'source_admission.json'),
        broader_goal_complete=False,independent_oos=False,production_eligible=False,
        orders_submitted=0,services_changed=0,file_hashes=files))
    print('SEALED',len(files),'files;16 native benches;two candidates rejected;broader goal active',flush=True)


if __name__=='__main__':main()
