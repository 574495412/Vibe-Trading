"""Seal completed October input validation, preserving the uncompleted goal."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    target=HERE/'evidence_manifest.json';assert not target.exists()
    r=read(HERE/'results.json');u=read(HERE/'union_native_results.json');e=read(HERE/'episode_results.json')
    a=read(HERE/'union_lineage_audit.json');full=read(HERE/'full_source_reconciliation.json');q=read(HERE/'excerpt_quality_audit.json')
    assert r['new_native_event_entry_calls']==205 and r['typed_direct_relationships']==7
    assert u['actual_native_reader_calls']==4530 and u['stock_decision_checks']==1510
    assert u['document_symbol_rows']==4084 and u['reviewed_documents']==305 and u['reviewed_symbols']==151
    assert e['native_episode_entry_calls']==108 and e['company_clock_checks']==36
    assert r['actual_historical_admissions']==u['actual_historical_annotation_admissions']==e['actual_historical_episode_admissions']==0
    assert a['document_rows_checked']==4084 and a['annotation_rows_checked']==610 and a['review_rows_checked']==305
    assert full['all_parent_manifest_files_reverified']==64334 and full['remaining_full_literal_hit_records_unreviewed']==167
    assert q['reviewed_source_bodies_checked']==305 and q['current_RSG_complete_primary_recovered']
    assert len(q['narrow_repeated_label_short_excerpt_findings'])==1
    for p,h in q['source_admission_file_hashes'].items():assert sha(p)==h,p
    for n,h in a['verified_table_hashes'].items():assert sha(HERE/n)==h,n
    for name,key in [('preparation_manifest.json','files'),('implementation_freeze.json','owner_hashes'),('union_implementation_freeze.json','owner_hashes')]:
        for p,h in read(HERE/name)[key].items():assert sha(p)==h,p
    for p,h in read(HERE/'input_dependencies.json').items():assert sha(p)==h,p
    protocol=read(HERE/'union_protocol.json')
    for p,h in protocol['input_hashes'].items():assert sha(p)==h,p
    for study in protocol['studies']:
        if study==HERE.name:continue
        for p,h in read(HERE.parent/study/'evidence_manifest.json')['files'].items():assert sha(p)==h,p
    parent=HERE.parent/'policy_full_corpus_native_20261113_v1'
    assert sha(parent/'terminal_evidence_manifest.json')==full['parent_terminal_manifest_sha256']
    for p,h in read(parent/'implementation_freeze.json')['owner_hashes'].items():assert sha(p)==h,p
    tests=read(HERE/'test_receipt_reused.json');assert tests['passed']==45 and sha(tests['original_log_path'])==tests['log_sha256']
    for p,h in tests['native_source_hashes'].items():assert sha(p)==h,p
    assert r['new_factor_analysis_calls']==r['new_accounts']==r['new_benches']==0
    macro=read(HERE/'existing_macro_evidence_refresh.json')
    assert macro['existing_actual_native_accounts_refreshed']==macro['existing_actual_initial_bench_rows']==4
    assert macro['new_accounts']==macro['new_benches']==0
    assert sha(Path(macro['source_study'])/'results.json')==macro['original_results_sha256']
    for row in macro['rows']:
        assert not row['meets_50_25']
        for p,h in row['observed_file_hashes'].items():assert sha(p)==h,p
    (HERE/'README.md').write_text('''# 宏观关联新闻：2025 年 10 月原生输入验证

本批在阅读及分类前冻结2025-10-01至10-31全部96条已封存来源，96条主文具备来源条件、0条来源未知，13份字面命中文件全部完成语义审核。83份未命中文稿未逐份审核，不代表无新闻。较大Q4库存已准备但11–12月29份命中文稿仍待审核；本批不称完成整个第四季度。

13份审核形成7条明确关联：2条监管、5条商业，归为6个声明故事组；另4条只属提及、2条关系未知。不是7个交易因子或6次已认证独立冲击。未给买卖方向、情绪分数或预期差赋值。

| 来源 | 原文支持的事实与保留条件 |
|---|---|
| HBAN | 披露已取得Fed/OCC批准及该交易全部必要监管批准；预计交割仍有其他条件，不等于已经完成。|
| CDAY/Dayforce | 美国HSR等待期已过、加拿大竞争法条件已满足；其他监管许可及股东批准仍待满足。不用现用名更换历史证券身份。|
| HOLX | 私有化协议已签署并公告，HSR/其他审批及CVR付款仍有条件；不是政府政策实际值或已经到账的现金。|
| CNP | 原文明示全资间接子公司拟出售VEDO；HSR/Ohio审查及交割条件保留，票据只在交割时签发，不当作已收到款项。|
| ALB | Ketjen/KPS及Eurecat两项私人出售协议仍附条件；预计现金和减值不等于已实现款项，同一声明组也不认证两项交易是同一经济冲击。|
| SWKS、QRVO | 各自披露同一合并协议，尚需股东及监管批准；两套来源时间相差6分41秒，同一故事不重复计为独立冲击。|
| PPL两份 | 子公司费率和CPCN事项分开：10月20日为待批准协议，10月28日另案裁定含批准、未批准及保留复议/申诉权。缺直接母公司股票绑定，均保持未知。|
| HON、OMC、IPG | 私人融资或债券交换进展中的一般宏观、关税及地缘风险清单，不当成新的政策决定；债券交换期限延长不升级并购监管状态。|
| RSG | 冻结片段误取目录页Item8标签；补读完整6320字符主文，实际有收入接近指引下端的预测，但未明确归因为关税/利率/战争，不造宏观冲击或一致预期差。|

审核覆盖完整冻结Item8及所有外部命中上下文，另读身份及交易前置文本；QRVO共同文本通过逐块精确比对复用已读SWKS部分，10处不匹配编辑全部阅读，外部上下文完全相同。没有阅读附件。完整记录在`reading_coverage_notes.json`。针对305份已审主文的有限目录重复标签检查只发现本次RSG一例，已补读；这不认证其余提取片段或未审来源全部完整。

## 实际原生验证

沿用并核验本地原生`issuer_event_news_at`、`latest_issuer_episode_disclosures_at`及来源/时钟读取器，不修改其代码。逐文边界169次公开入口调用覆盖52个文稿时钟和未来截断比较；原10月31日决策的12股票输入另36次，共205次。该月末本批7条关系可用；这12股尚有6条已可用但未审来源，不能当作无事件。

合并14个已声明范围形成4084条来源、305份审核、151个已审股票标识；原来源未知307条保留，区别于全量采集器368条未知。合并关系159条明确关联、129条提及、17条未知。原来九个决策加10月31日，共1510个股票决策、4530次原生入口调用；均对照独立逐行来源/审核时钟，并截断未来文稿和审核信息。10月31日合并可用14条关系、13个故事组，不是完整新闻覆盖。

原生episode入口另108次，覆盖36个公司时钟场景，包括共同声明的不同公司时钟、HBAN/CDAY附条件审批进展、PPL未知，以及OMC/IPG债券事项不能替代既有监管状态。期满不自动升级为完成；底层委托读取没有重复计入公开调用。全批共4843次公开输入调用，不能称为4843项单元测试或策略。

独立核对4084条文稿、610条双时钟审核记录及305份审核全部字段。重新核验采集器封存64334个文件；305份审核均匹配相同来源，公司、accession、原文散列和发布/可用时钟完全一致。5861条就绪来源中472条字面命中，仍有167条命中未审；5389条非命中文稿也未获“无新闻”认证。既有45项测试及其来源/通过日志散列核对后复用，新单元测试0。

预检曾假设所有旧审核都有accession字段而失败；已改为从对应来源URL推导身份，并保留原错误和依赖步骤日志，发生在合并冻结及原生查询前。没有更改旧审核、分类或经济规则。

## 收益及来源边界

实际人工审核发生在2026年，与“原接受时间加一小时”的回溯处理假设严格分开；所有历史实际审核准入均为0。反事实新闻关系不等于已存在历史自动分类器、首次可得认证或政府实际值。附件、非8-K、未审主文及其余时间覆盖继续未知，`coverage_complete=False`、`operative_status_certified=False`。

本批新factor_analysis、资金账户、bench、接受因子均为0，年化/回撤不赋值。没有证据据此提高收益，50%/25%研究目标仍未完成。原有宏观账户结果见`../macro_news_participation_native_20261113_v3/README.md`；不能用本批输入调用数代替收益结果。未新增来源HTTP、行情、分红或公司行动账户流水采集，无订单、部署或服务变更。

另只读刷新既有FOMC及基准四个真实原生账户：读回success状态、实际SQLite初始bench和禁用状态，从原生净值重算日历年化/回撤，均与原结果相符。标准成本FOMC35.21%/19.94%，原基准34.40%/19.98%；双倍成本分别33.38%/20.32%与32.88%/20.33%。沿用完整2023-04-03至2026-09-30、USD10000、无杠杆整数股、排除全部现金分红及原0.3%佣金/最低USD1/0.1%滑点合同。不是本批新回测或独立样本外，也均未达到50%/25%。详见`existing_macro_evidence_refresh.json`。

证据：`results.json`、`union_native_results.json`、`episode_results.json`、`union_lineage_audit.json`、`full_source_reconciliation.json`、`excerpt_quality_audit.json`及`evidence_manifest.json`。
''')
    inventory=HERE.parent/'policy_semantic_2025q4_native_20261114_v1'
    save(inventory/'status.json',dict(status='prepared_quarter_with_completed_October_substage',quarter_hit_documents=42,completed_October_hit_documents=13,pending_November_December_hit_documents=29,
        completed_substage=str(HERE),quarter_classification_complete=False,quarter_native_verification_complete=False,new_accounts=0,new_FA=0,new_benches=0,goal_complete=False))
    files=sorted(p for p in HERE.rglob('*')if p.is_file()and p!=target and '__pycache__'not in p.parts)
    output=dict(sealed_at=datetime.now(timezone.utc).isoformat(),repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        files={str(p):sha(p)for p in files},source_dependencies=read(HERE/'input_dependencies.json'),union_dependencies=protocol['input_hashes'],
        native_owner_hashes=read(HERE/'implementation_freeze.json')['owner_hashes'],union_owner_hashes=read(HERE/'union_implementation_freeze.json')['owner_hashes'],
        new_reviewed_sources=13,new_direct_relationships=7,union_document_symbol_rows=4084,union_reviewed_documents=305,
        total_new_native_public_entry_calls=4843,union_stock_decision_checks=1510,episode_company_clock_checks=36,new_tests=0,existing_tests_reused=45,
        full_collector_manifest_sha256=full['parent_terminal_manifest_sha256'],remaining_literal_hits_unreviewed=167,source_and_prior_studies_unchanged=True,
        native_implementations_unchanged=True,independent_full_field_lineage_verified=True,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,
        calendar_cagr=None,max_drawdown=None,goal_complete=False,production_eligible=False,orders=0,services_changed=False)
    save(target,output)
    for p,h in output['files'].items():assert sha(p)==h,p
    print('SEALED_OCTOBER_NATIVE_INPUTS',len(files),sum(p.stat().st_size for p in files),sha(target),flush=True)

if __name__=='__main__':main()
