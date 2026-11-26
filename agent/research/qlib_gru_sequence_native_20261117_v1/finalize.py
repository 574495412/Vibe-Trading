"""Close only a fully verified rejected study; never promote partial training."""
from datetime import datetime,timezone
from pathlib import Path
import json,shutil,sqlite3
from freeze import HERE,read,save,sha


def main():
    assert not(HERE/'evidence_manifest.json').exists()
    result=read(HERE/'results.json');verified=read(HERE/'sequence_models_verification.json')
    statistics=read(HERE/'native_FA_verification.json');causal=read(HERE/'causal_verification.json')
    terminal=read(HERE/'terminal_process_receipts.json');process=read(HERE/'runtime/process.json')
    assert terminal['primary_fit_and_FA']['actual_exit_code']==0
    assert terminal['full_source_forward_and_FA_audit']['actual_exit_code']==0
    assert len(terminal['native_future_prefix_audit']['components'])==2
    assert all(r['actual_exit_code']==0 for r in terminal['native_future_prefix_audit']['components'])
    assert process['status']=='terminal_success' and process['completed_model_fits']==42 and process['completed_daily_predictions']==877
    # A pass needs the separately authorized frozen conditional native account
    # work, not this rejection-only closer. Never silently seal a partial pass.
    assert result['status']=='predictive_rejection' and not result['predictive_gate']
    assert result['actual_accounts']==result['actual_benches']==0
    assert result['account_CAGR'] is None and result['account_maximum_drawdown'] is None
    assert verified['primary_models_verified']==42 and verified['prediction_days']==877
    assert verified['maximum_prediction_error']==0 and statistics['actual_FA_calls']==6
    assert statistics['IC_observations']==3504 and statistics['group_diagnostic_cells']==17520
    assert causal['status']=='verified' and len(causal['probes'])==4 and causal['torch_threads']==2
    assert causal['actual_native_fit_calls']==46
    assert read(HERE/'source_stock_refit.json')['status']=='actual_source_fullsize_fit_exact'
    assert read(HERE/'source_stock_refit.json')['source_parameter_values_exact']==41537
    assert '12 passed' in(HERE/'tests_model.log').read_text()
    assert '9 passed, 3 skipped' in(HERE/'tests_optional_dependency.log').read_text()
    adapter=read(HERE/'account_adapter_verification.json')
    assert '17 passed' in(HERE/'tests_account_adapter.log').read_text()
    assert adapter['selector_comparisons']==252 and adapter['target_weight_cells_exact']==2520
    assert adapter['native_interface_test_cases']==17
    for path,h in adapter['owners'].items():assert sha(path)==h,path
    frozen=read(HERE/'implementation_freeze.json');protocol=read(HERE/'protocol.json')
    for group in ['files','source_files','input_files','dependency_files']:
        for path,h in frozen[group].items():assert sha(path)==h,path
    for path,h in protocol['original14financial_files_exact'].items():assert sha(path)==h,path
    for path,h in read(HERE/'audit_implementation_freeze.json')['files'].items():assert sha(path)==h,path
    for path,h in read(HERE/'mid_anchor_audit_freeze.json')['owners'].items():assert sha(path)==h,path
    for path,h in read(HERE/'mid_anchor_audit_freeze.json')['closed_model_files'].items():assert sha(path)==h,path
    addendum=read(HERE/'audit_implementation_addendum.json');correction=read(HERE/'audit_counter_correction.json')
    for path,h in addendum['files'].items():
        actual=sha(path)
        if actual!=h:
            assert path==str(HERE/'audit_causality.py')
            assert sha(correction['prior_causal_audit_exact_source'])==h==correction['prior_causal_audit_source_sha256']
            assert actual==correction['current_causal_audit_source_sha256']
    # Actual native SQLite, not a registration/link response or group curve.
    store=HERE/'runtime/sdm';aid=read(HERE/'runtime/sdm_registration.json')['artifact']['id']
    assert read(HERE/'runtime/bench_readback.json')==[]
    assert read(HERE/'runtime/sdm_disable.json')['status']=='ok'
    with sqlite3.connect((store/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as source:
        assert source.execute('SELECT count(*) FROM artifacts').fetchone()[0]==1
        assert source.execute("SELECT count(*) FROM artifacts WHERE id=? AND status='disabled'",(aid,)).fetchone()[0]==1
        assert source.execute('SELECT count(*) FROM bench_history').fetchone()[0]==0
        with sqlite3.connect(store/'strategy_store_snapshot.db') as target:source.backup(target)
    save(HERE/'terminal_state_readback.json',dict(verified_at=datetime.now(timezone.utc).isoformat(),
         disabled_artifacts=1,actual_accounts=0,actual_benches=0,original14financial_files_exact=True,
         frozen_sources_inputs_dependencies_owners_exact=True,main_exit_code=0,model_fits=42,
         audit_real_source_refits=1,daily_forecasts=877,actual_FA_calls=6,goal_complete=False))
    (HERE/'README.md').rename(HERE/'README_inflight.md')
    lines=['# GRU 20日价量序列：完整原生预测检验拒绝','',
      '42次真实月度重训、877个逐日预测和6次实际factor_analysis均完成，独立核对通过。'
      '完整窗口及前后半的预先冻结预测门槛未通过，未进入条件资金账户；新增实际账户／SQLite bench均0，年化／回撤为null。'
      '原34.40%年化／19.98%回撤基准与所有失败保留，50%／25%目标仍未完成。','',
      '| 预测范围 | IC均值 | IR | 正IC比例 | 有效交易日 |','|---|---:|---:|---:|---:|']
    for key,label in [('all','完整窗口'),('first_half','前半'),('second_half','后半')]:
        s=result['summaries'][key];lines.append(f"| {label} | {s['ic_mean']:.6f} | {s['ir']:.4f} | {s['ic_positive_ratio']:.2%} | {s['ic_count']} |")
    lines+=['',
      '门槛为三个范围均IC>0.03、IR>0.5、正IC比例>55%。不因失败改方向、字段、序列长度、标签、'
      '种子、后端、批次、轮数、早停、窗口、门槛、费用或持仓挽救。分组指数没有资金、费用和成交会计，不能当成策略年化。','',
      '来源为Microsoft Qlib@54355232463878d2eebb91fe0ee5fa7fa1f5976c的GRU Alpha158配置及pytorch_gru_ts，'
      '七份原始源码／许可GET和11次原生DocReader分段读取。20字段按原Alpha158列序筛选，保留20实际日序列、'
      '两层64隐藏单元GRU、Adam2e-4、MSE、梯度值裁剪3、batch800、200轮上限、验证10轮无提升早停和最佳参数恢复。'
      '训练、验证丢弃不完整批次，推断保留余数；源.squeeze单样本边界通过保留样本维修正。','',
      '本地session_sequence_learning是原生统计回调扩展，不是独立账户引擎。复用Registry导出的日频银行，'
      '20项既有价量字段在内存选取；无新增行情、SEC、新闻、分红或公司行动采集。目标是close[t+2]/close[t+1]-1'
      '的单交易日收益，CSRankNorm归一；20日序列不是持有期。24完整月滚动、末6月验证、当前月排除、'
      '成熟目标与验证边界清理沿用原生时钟。训练标准化不看验证／实时区间。','',
      '来源差异仍保留：本地美国固定495池、当前版本公共数据、float32字段、日期优先样本序、CPU两线程／零worker／'
      'seed0／Torch2.6.0及滚动窗口；真实日历槽不依据历史行未来标签可得性删行／填行，区别于源DK_L及ffill+bfill。'
      '原始UNKNOWN保留，只在模型输入中训练median/MAD后填零。没有声称原Qlib SDK、中国数据或资金账户精确复现。','',
      f"独立执行归档源网络重载全部42份参数，核对{verified['prediction_cells']}个股票预测，最大误差0；"
      f"逐份重建训练／验证坐标、目标与标准化参数，核对{statistics['IC_observations']}个IC和{statistics['group_diagnostic_cells']}个分组指数单元。"
      '源训练方法合成4轮与80预测逐位一致；另用归档GRU.fit在187279／60776真实训练／验证行上完整重训13轮，'
      '26个损失及41537参数完全一致。这1次复现是核验，不是新增候选。','',
      f"两个事先确定的首／中锚点，真实未来字段及未成熟目标扰动和历史截断，通过原生接口比较{causal['actual_native_fit_calls']}次"
      f"分区输入及{causal['actual_prediction_days']}个预测日，均逐位一致；恢复模型前必须核对实际训练输入散列。"
      '首次单锚点线程设置未显式记录的核对与两线程重复均保留；未来槽总数与有限字段实改数分开，计数修复未重训、未改预测。','',
      '12个最终检查通过；无Torch的项目默认环境为其中9通过／3跳过，不与12相加。初始2失败／10通过为夹具样本数及参数数量断言，'
      '均在真实拟合前修正。预启动散列记录读到了自身未关闭日志的失败也保留，仅在真实拟合前修复封存程序，协议参数未改。','',
      '新增本地PanelRankingSignalEngine沿原生generate／timed-selector接口读取SHA固定分数与预算，未实现另一套账户。'
      '额外17项检查验证未来分数不改写旧执行、实际持仓、整数股及T+1；42个原预算点展开877执行日，252组原选择器比较的2520个权重逐位一致。'
      '首轮将聚合交易费列误作逐笔成交费断言的失败保留，改为读取不可变fills.jsonl后通过。对未知／非正收盘价的新增检查通过；'
      '这些均为工程证据，0新增研究账户。条件账户仍需数据、去重、原生成本及单独的存储准入。','',
      '原计划只有完整预测／去重通过后才启动raw、75%原分数+25%GRU和同掩码日频对照各标准／双倍成本共6账户，'
      '使用原完整USD10000、固定股票池、整数股现金、原结算、无杠杆、排除现金分红合同和原生hypothesis/config/SignalEngine/backtest/link/实际bench。'
      '条件未满足，未执行该账户链。1个隔离策略记录disabled，SQLite快照实际bench0。注册默认decay_horizon20是非操作元数据，'
      '源标签单日、序列20日与条件日频调仓分别保留。','',
      '当前窗口已重复观察，不是独立样本外。宏观／新闻账户研究见[已有汇总](../macro_news_participation_native_20261117_v8/README.md)，'
      '本批只检验价量时序；没有声称新闻文本已进入GRU，也不把共同宏观状态复制成495个独立股票样本。'
      '未安装或修改共享依赖、没有订单、部署或运行服务变更。','',
      '[完整结果](results.json) · [独立模型核对](sequence_models_verification.json) · [原生FA核对](native_FA_verification.json)'
      ' · [因果回放](causal_verification.json) · [真实源训练复现](source_stock_refit.json) · [关闭状态](terminal_state_readback.json)'
      ' · [冻结协议](protocol.json) · [证据清单](evidence_manifest.json)']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    excluded={'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm','evidence_manifest.json'}
    files={str(q.relative_to(HERE)):sha(q) for q in HERE.rglob('*')
           if q.is_file() and '__pycache__' not in q.parts and q.name not in excluded}
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,
         primary_model_fits=42,audit_real_source_refits=1,daily_forecasts=877,actual_FA_calls=6,
         actual_accounts=0,actual_benches=0,goal_complete=False,independent_OOS=False))
    print('SEALED_NATIVE_SEQUENCE_REJECTION',len(files),sha(HERE/'evidence_manifest.json'),flush=True)

if __name__=='__main__':main()
