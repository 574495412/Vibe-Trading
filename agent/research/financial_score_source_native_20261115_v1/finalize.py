"""Seal four source-admission decisions and native quarterly-input evidence."""
from datetime import datetime,timezone
from pathlib import Path
import sqlite3,shutil
from common import HERE,ROOT,read,save,sha
def main():
    assert not(HERE/'evidence_manifest.json').exists();p=read(HERE/'protocol.json');f=read(HERE/'implementation_freeze.json');r=read(HERE/'screen_results.json');v=read(HERE/'independent_verification.json')
    for group in ['owner_hashes','input_hashes','raw_source_hashes']:
        for name,h in f[group].items():assert sha(name)==h,name
    for name,h in read(HERE/'audit_owner_freeze.json')['files'].items():assert sha(name)==h,name
    assert not r['coverage_gate']and not r['conditional_account_admission']and r['actual_factor_analysis_calls']==0
    assert r['minimum_stocks']==39 and r['maximum_stocks']==85 and v['issuer_states_checked']==20916 and v['available_states_checked']==2933
    assert '55 passed'in(HERE/'tests.log').read_text();assert v['price_only_label_cells']==20314 and v['existingratio_max_error']==0
    dbpath=HERE/'runtime/sdm/strategy_store.db';snapshot=HERE/'runtime/strategy_store_snapshot.db'
    with sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)as db,sqlite3.connect(snapshot)as backup:
        n=db.execute('select count(*)from bench_history').fetchone()[0];disabled=db.execute("select count(*)from artifacts where status='disabled'").fetchone()[0]
        assert n==0 and disabled==1;db.backup(backup)
    save(HERE/'actual_store_readback.json',dict(actual_benches=0,disabled_source_study_factor_records=1,snapshot_path=str(snapshot),snapshot_sha256=sha(snapshot)))
    original=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')
    for name,h in original['original14financial_files_exact'].items():assert sha(name)==h,name
    save(HERE/'original_baseline_readback.json',original)
    admission=read(HERE/'source_admission.json');inp=read(HERE/'runtime/input_admission.json');dedup=read(HERE/'runtime/deduplication.json');prefix=read(HERE/'runtime/prefix_checks.json')
    save(HERE/'final_status.json',dict(status='input_admission_rejected_predictive_and_returns_untested',source_candidates_reviewed=4,new_source_code_GETs=8,new_primary_paper_GETs=1,new_Registry_definitions=0,core_definitions_unchanged=105,new_accepted_stock_alphas=0,actual_factor_analysis_calls=0,accounts=0,actual_benches=0,new_funded_calendar_CAGR=None,new_funded_max_drawdown=None,goal_complete=False,independent_OOS=False,orders=0,services_changed=False))
    lines=['# 财务信号来源与季度现金输入：未通过准入','',
        '完成四个来源候选核对，并通过原生模块重建季度现金/短期投资与资产数据。它们均未通过各自来源或输入准入，预测和账户收益尚未测试：本轮factor_analysis=0、账户=0、实际bench=0，年化/回撤未知。没有新增有效alpha或达标策略；原34.40%/19.98%组合和50%/25%目标保持不变。','',
        '| 来源候选 | 真实核对结论 | 本轮状态 |','|---|---|---|',
        '| Piotroski PS | 需最高BM分位及真实普通股账面权益/公司市值；固定代码部分缺失记分、利润率式与常见简述不同 | 来源/数据未准入，未实施 |',
        '| Mohanram MS | 最低BM筛选先于行业中位数及稀疏季度滚动窗口，含原季度流量和年度时钟 | 来源/数据未准入，未实施 |',
        '| 季度ROA | 源码分母为三个月前的已知资产快照，并非简单年度ROA | 现有严格母公司持续经营季度利润的覆盖上限25–62股，低于每期50股要求；未构造分母/新因子 |',
        '| 季度现金及短期投资/资产 | 比率算式可复用既有Registry；不需要市值 | 已完成原生输入和比率计算，覆盖39–85股，部分月份不足50；止于输入阶段 |','',
        '## 固定来源与复现范围','',
        '固定OpenSourceAP/CrossSection@9f053398c4995651d822e90d81526d0644c6f3e5，完整阅读PS、MS、roaq、Cash的Python和旧Stata实现。8次GitHub原文GET均200，每个文件的Git blob SHA与既有完整固定树一致；GPL2、SignalDoc和树复用原字节。没有执行、导入或复制来源账户/信号脚本作为本地主实现。','',
        '另取得UCLA保存的Piotroski Selected Paper84、2002年1月版本42页PDF，真实HTTP200；原生DocReader抽取第7–13页且各页未截断，人工核对第8–10页，渲染视觉核对第9页。不是声称读完42页或取得原2000年期刊版本全部代码。原文的年初/平均资产基准、真实毛利率变化和未增发信号，与固定PS内核并非逐式相同；后者使用当期EBIT/sales减当期EBIT/上一年sales，缺失/除零还触发Stata式无穷比较，部分滞后/流动负债不受最后缺失检查约束。这些差异保留，未凭直觉修正后称源码复现。','',
        'PS/MS所需普通股账面权益、当期公司市值和原市场/BM筛选尚未认证。已有披露股数市值代理不是原义mve_permco；不把总股东权益、普通股面值、旧披露股数乘股价或广义质量分数冒充这些输入。季度ROA的25–62股只是当前分子上限，新增分母不会增加合格数，因此未继续无效构建或放宽盈利身份。','',
        'Cash来源并非只写cheq/atq：它先按gvkey/rdq处理每月Compustat副本，原代码只保留重复组的第一条、单条组被丢弃；再按公告月延长三个月，冲突留最新rdq。真实独立SEC accession没有被人为复制以模仿这个中间表步骤。原始rdq/Compustat及Palazzo2012完整论文未复现。','',
        '## 原生输入与真实覆盖','',
        '本地Vibe-Trading0.1.18、HEAD915f2713e2d5476a26663c69f32c5a9a1d4bea64加本地扩展。新增backtest.loaders.sec_quarterly_cash复用原生点值核验，按当前报告期、accession/form/filed、USD点值和acceptance+1h选取资产及现金/短期投资。仅接受原始合并字段，或两条明确不重叠组成字段；不将缺失短期投资记为0，不把无效合并字段用组成项救回。零现金有效，现金+投资不得超过资产；冲突、未知最新报告及过期保持UNKNOWN。','',
        '选择最新已知财政报告/修订，包括10K年末资产负债表点值；不合成Q4流量。沿用来源公告月及之后两个月的支持范围，另限财政期末年龄183天。公告月按纽约时区而非UTC，当前文件/一小时处理假设不认证历史首次可得或原历史版本。','',
        '复用498发行人的1239份已缓存原始SEC事实/元数据文件，未新取财务或市场数据。重建23399条原始季度/年末余额记录、42决策月共20916个发行人状态：2933个可用、15469个缺少明确的现金/投资组合、1362个超过来源三个月支持、1088个资产未知/无效、63个合并与组成字段冲突、1个财政期末过旧。原始元数据错误0。缺少可准入字段不表示公司没有现金或投资。','',
        '实际复用Registry fund_cash_to_assets的除法及截面样本标准差zscore接口，输入显式为更广的现金+短期投资；不把既有genericcash-only注释当数据来源证明。该数学比率不是新定义，core库存保持105。既有字段的252天decay元数据不是本轮月频标签/持有期；来源研究记录声明21日尺度，未改原定义。最终2872个合格股票月，每个决策39–85股，原50股覆盖门槛未通过，因此没有调用factor_analysis或拟定收益。','',
        '该覆盖门槛、原股票池/42月窗口、标准和双倍成本、75/25潜在组合规则都在新现金暴露之前冻结；没有改成仅现金、扩大标签别名、缩短期限或更改股票样本来填足覆盖。新的数据映射若日后另行研究，必须保留本批失败及独立来源依据。','',
        '## 独立验证与边界','',
        f"55项相关检查通过：19个新季度/零值/缺失/冲突/时区/过期案例，36个既有现金及季度利润输入检查。独立重选全部20916个状态，核对2933个已知状态和8167条真实源字段；632个状态使用合并标签，2301个使用两条明确组成项。既有比率/截面变换最大误差0。20314个继承标签逐项匹配名义价格端点，排除现金分红；本轮没有改变标签或未知掩码。",'',
        f"498个发行人的真实源前缀检查通过，其中{sum(x['actual_future_fact_rows_changed']>0 for x in prefix)}个具备实际未来字段，共扰动16495条现金/资产事实并截断未来申报，过去选择一致。该检查不认证所有未知事件或当年API版本。辅助比率审计的初稿在读取原生zscore定义后、任何真实暴露前就更正为样本SD/无epsilon版本；初稿、明确的v2及审计冻结均保留，没有因收益更改公式。",'',
        f"缓存依赖检查完成{len(dedup['compared'])}个有足够共同支持的同行面板，另{len(dedup['skipped'])}个支持不足；未见>.99平均绝对Pearson，但输入准入失败且原比率本已存在，不能称新独立alpha。",'',
        '一个隔离SDM来源研究记录disabled，实际SQLite bench0，保存稳定逻辑备份。原基准14个主要财务文件当前哈希一致，不认证原可变SQLite历史字节保管。来源/数据不准入不是经济策略失败，更不是零收益。没有订单、部署、服务变更、提交推送或新行情/SEC/分红/公司行动采集；该股票池/窗口已多次观察，不是独立样本外。','',
        '来源：[PS固定代码](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/PS.py)、[MS固定代码](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/MS.py)、[roaq固定代码](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/roaq.py)、[Cash固定代码](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/Cash.py)、[Piotroski2002保存版本](https://www.anderson.ucla.edu/documents/sites/about/clubs/asam/F-Score.pdf)。','',
        '证据：[来源准入](source_admission.json)、[冻结协议](protocol.json)、[冻结实现/1239源文件](implementation_freeze.json)、[实际输入结果](screen_results.json)、[独立核对](independent_verification.json)、[SQLite读回](actual_store_readback.json)、[最终状态](final_status.json)。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    dest=HERE/'owner_sources';dest.mkdir();archive=[]
    for name,h in f['owner_hashes'].items():
        source=Path(name);target=dest/(h+'_'+source.name);shutil.copyfile(source,target);assert sha(target)==h;archive.append(dict(original=name,archived=str(target),sha256=h))
    save(HERE/'owner_source_archive.json',archive)
    excluded={'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm','evidence_manifest.json'}
    files={str(x.relative_to(HERE)):sha(x)for x in HERE.rglob('*')if x.is_file()and '__pycache__'not in x.parts and x.name not in excluded}
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,dependencies={**f['owner_hashes'],**f['input_hashes'],**f['raw_source_hashes']},source_candidates=4,new_Registry_definitions=0,actual_factor_analysis_calls=0,accounts=0,actual_benches=0,goal_complete=False))
    for name,h in files.items():assert sha(HERE/name)==h,name
    print('SEALED_FINANCIAL_INPUT_ADMISSION',len(files),sha(HERE/'evidence_manifest.json'),flush=True)
if __name__=='__main__':main()
