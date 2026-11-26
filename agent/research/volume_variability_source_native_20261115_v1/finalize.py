"""Seal the source-volume variability rejection and native contract extension."""
from datetime import datetime,timezone
from pathlib import Path
import json,shutil,sqlite3
from common import HERE,ROOT,read,save,sha
def main():
    assert not(HERE/'evidence_manifest.json').exists()
    p=read(HERE/'protocol.json');f=read(HERE/'implementation_freeze.json');result=read(HERE/'screen_results.json');audit=read(HERE/'independent_verification.json')
    for group in ['owner_hashes','input_hashes']:
        for name,h in f[group].items():assert sha(name)==h,name
    assert not result['conditional_account_admission']and not result['predictive_gate']and not result['duplicate']
    assert result['actual_factor_analysis_calls']==6 and audit['native_group_NAV_points']==840 and audit['independent_price_only_labels_checked']==20314
    assert '33 passed'in(HERE/'tests.log').read_text()
    correction=read(HERE/'audit_correction.json');assert sha(HERE/'verify_v2.py')==correction['new_verifier_sha256']
    dbpath=HERE/'runtime/sdm/strategy_store.db';snapshot=HERE/'runtime/strategy_store_snapshot.db'
    with sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)as db,sqlite3.connect(snapshot)as backup:
        assert db.execute('SELECT count(*)FROM bench_history').fetchone()[0]==0
        assert db.execute("SELECT count(*)FROM artifacts WHERE status='disabled'").fetchone()[0]==1
        assert db.execute('SELECT count(*)FROM artifacts').fetchone()[0]==1;db.backup(backup)
    save(HERE/'actual_store_readback.json',dict(actual_initial_benches=0,disabled_research_factor_records=1,snapshot=str(snapshot),snapshot_sha256=sha(snapshot)))
    original=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    for name,h in original['original14financial_files_exact'].items():assert sha(name)==h,name
    save(HERE/'original_baseline_readback.json',original)
    save(HERE/'final_status.json',dict(status='rejected_frozen_positive_predictive_gates',actual_new_factor_analysis_calls=6,new_Registry_definitions=1,core_definitions=105,core_research_definitions=96,new_accepted_stock_alphas=0,native_accounts=0,native_benches=0,new_funded_calendar_CAGR=None,new_funded_max_drawdown=None,conditional_accounts_not_dispatched=True,goal_complete=False,independent_OOS=False,orders=0,services_changed=False))
    dedup=read(HERE/'runtime/deduplication.json');maximum=dedup['compared'][0]
    lines=['# 成交量波动：原生因子筛选未通过','',
        '新增研究定义core_neg_monthly_volume_sd36，完成Registry计算与6次实际factor_analysis，未通过冻结的正向预测门槛，停止组合和账户阶段。原34.40%年化/19.98%最大回撤组合保留，没有新增账户、bench或收益改善；50%年化/25%回撤目标未完成。','',
        '| 样本 | IC | IR | 正IC比例 |','|---|---:|---:|---:|']
    for key,label in [('all','完整42月'),('first_half','前21月'),('second_half','后21月')]:
        s=result['summaries']['raw'][key];lines.append(f"| {label} | {s['ic_mean']:.6f} | {s['ir']:.4f} | {s['ic_positive_ratio']:.2%} |")
    lines+=['','预先冻结IC>0.03、IR>0.5、正IC比例>55%，完整样本和两半均须通过。全部未通过联合门槛；不翻转符号、不改36/24月窗口、权重、持有期、股票池或成本。20,369个可用股票月、每期466–493只股票；覆盖不等于有效预测。','',
        '## 来源与区别','',
        '完整阅读固定[OpenSourceAP VolSD.py](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/VolSD.py)、legacy VolSD.do，以及std_turn两个版本，共4次HTTP200，逐个对固定Git树的blob SHA核验。GPL2参考只归档阅读，不复制、导入或执行原脚本/工具。元数据保留负方向、月度特征及NYSE过滤说明。','',
        '实际VolSD内核是36个月月度成交股数的样本标准差，至少24个非缺失月；并非名称所说的方差，也不是成交量趋势、美元成交额、换手率或变异系数。当前月缺失时，只要36月窗口仍有24个有效月，源统计量仍可有效。零成交量是真实观察，不填补未知月份、不压缩日历。','',
        '作者机构的[论文摘要](https://research.iimb.ac.in/fac_pubs/1268/)讨论美元成交量/换手率变动与收益的负关系及多变量控制；本轮没有阅读全文，不能把原始月度股数SD单变量筛选称为论文回归复现。Python/Stata内核不实施NYSE过滤，SignalDoc的组合定义另有该过滤；本地明确保留固定2022美国495股而非悄悄更换市场样本。','',
        '复用既有原生monthly_share_volume的2020Jan–2026Sep共81个完整月/495股、完整XNYS会话的名义股数汇总。输入仍是既有重构的条件股数口径，不认证CRSP或原始逐笔成交。SD随股票股数单位改变，不像既有OLS斜率/均值的成交量趋势具单位不变性；不同股票及窗口内单位变动仍是来源限制，没有伪造调整系数。','',
        '相关std_turn源码除了计算36月成交股数/流通股数的SD，还剔除当期市值第4/5分位；元数据文字没有列出这一剔除。需要可靠月度CRSP式shrout、价格/市值和明确股票池。没有拿SEC申报股本或常数分母替代，也不增收股本/分红数据；该候选本轮0定义/0FA/0账户。','',
        '## 原生工作流扩展','',
        '本地项目0.1.18、HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64加本地扩展。src.quantlib.volume_variability拥有完整月历/36月/样本SD/min24统计量，Registry定义保留负方向，实际FactorAnalysisTool产生预测与分组诊断。没有外部因子筛选引擎或资金模拟器。','',
        '原Registry nullable_columns仅接受财务字段，首次测试因此拒绝本源的“当前月未知但历史样本充足”统计。已通过原接口增加明确的月度volume许可，仅当frequency恰为[1M]且volume显式声明nullable才生效；日度volume、所有价格仍保持严格默认，列存在性、轴一致性和源统计最低样本继续检查。其他旧因子没有隐式启用。该变更在任何真实新因子暴露/结果之前完成；首轮2失败/18通过日志保留。','',
        '33项相关检查通过：15个新统计/未知/日历/原生nullable范围案例、9个全core合约检查、9个既有财务nullable检查。当前core105=3upstream+96research+6validatedcrypto，是定义库存，不是105个有效股票alpha。','',
        '原财务合同保持USD10000、2023-04-03至2026-09-30、固定2022US495股、无杠杆整股、原生结算、全部现金分红排除、原标准/双倍成本、42月Top10/drop1/自适应预算。只在全部门槛通过时才允许冻结的75/25组合及同可用性对照账户，本批未触发。','',
        '## 独立验证与保留记录','',
        f"独立Decimal样本SD核对全部{audit['monthly_source_states_checked']}个月度源状态，其中{audit['finite_SD_states_checked']}个有限SD；最大绝对误差{audit['maximum_absolute_SD_error']:.3g}股、最大相对缩放误差{audit['maximum_relative_scaled_SD_error']:.3g}。首/中/末三个锚点真实未来数据扰动和截断重算，过去值逐字节一致。",'',
        '20,314个标签独立核对名义价格端点，排除全部现金分红；保留原先定义的可用性掩码，旧总回报文件只供布尔掩码校验，没有将其数值当本轮标签。首轮辅助审计漏掉该继承掩码而拒绝，实际correct_labels所有者核对后，仅新增verify_v2修正辅助核对，旧冻结审计/失败日志保留。原因子、标签、6次FA、方向及门槛均未改、未重跑。','',
        f"独立核对6次实际FA的168行IC（重叠分段，不是168个独立月份）和840个分组NAV单元，最大组NAV误差{audit['maximum_group_NAV_error']:.3g}。分组曲线不代表成交、费用或资金账户收益。",'',
        f"去重检查{len(dedup['compared'])}个有足够共同支持的缓存面板，另{len(dedup['skipped'])}个支持不足；最高平均绝对Pearson为{maximum['mean_abs_pearson']:.6f}，对应旧负美元成交额，未超0.99。既有成交量趋势、股数发行/文本等缓存和Alpha158输入均纳入可支持的检查，不声称覆盖全部Registry或证明独立alpha。",'',
        '一个隔离SDM因子记录已disabled，实际SQLite bench为0，保留稳定数据库备份。原基准14个主要财务文件当前哈希全部一致，历史失败/UNKNOWN均保留。没有新行情、SEC、分红、公司行动采集、订单、部署、服务变更、提交或推送。当前文件哈希不认证历史首次可得，多次观察过的股票池/窗口不是独立样本外。','',
        '证据：[冻结协议](protocol.json)、[实现/输入冻结](implementation_freeze.json)、[源字节和blob回执](source_receipts.json)、[原生筛选结果](screen_results.json)、[独立核对](independent_verification.json)、[源码准入](related_source_admission.json)、[实际SQLite](actual_store_readback.json)、[最终状态](final_status.json)。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    dest=HERE/'owner_sources';dest.mkdir();archived=[]
    for name,h in f['owner_hashes'].items():
        source=Path(name);target=dest/(h+'_'+source.name);shutil.copyfile(source,target);assert sha(target)==h;archived.append(dict(original=name,archived=str(target),sha256=h))
    save(HERE/'owner_source_archive.json',archived)
    excluded={'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm','evidence_manifest.json'}
    files={str(x.relative_to(HERE)):sha(x)for x in HERE.rglob('*')if x.is_file()and '__pycache__'not in x.parts and x.name not in excluded}
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,dependencies={**f['owner_hashes'],**f['input_hashes']},native_factor_analysis_calls=6,native_accounts=0,actual_benches=0,goal_complete=False))
    for name,h in files.items():assert sha(HERE/name)==h,name
    print('SEALED_VOLSD_REJECTION',len(files),sha(HERE/'evidence_manifest.json'),flush=True)
if __name__=='__main__':main()
