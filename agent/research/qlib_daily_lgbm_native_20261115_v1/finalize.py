"""Seal complete daily-source statistical calibration and its rejected result."""
from datetime import datetime,timezone
import shutil,sqlite3
from run_models import HERE,ROOT,read,save,sha
def main():
    assert not(HERE/'evidence_manifest.json').exists()
    result=read(HERE/'results.json');v=read(HERE/'daily_models_verification.json');c=read(HERE/'daily_input_causal_verification.json');prepared=read(HERE/'daily_inputs_prepared.json')
    assert result['status']=='predictive_rejection'and not result['conditional_account_admission']
    assert v['primary_models']==42 and result['actual_factor_analysis_calls']==6 and v['actual_accounts']==v['actual_benches']==0
    for name,h in prepared['outputs'].items():assert sha(name)==h,name
    for name,h in read(HERE/'prediction_freeze.json')['owners'].items():assert sha(name)==h,name
    for row in read(HERE/'source_receipts.json'):assert sha(row['path'])==row['sha256']
    # Reuse/verify the exact preexisting native dependencies, with no install
    # or change to shared runtime. Original receipt predates this study.
    old_dep=HERE.parent/'qlib_double_ensemble_native_20261115_v1/dependency_preflight.json';dep=read(old_dep)
    for name,h in dep['files'].items():assert sha(name)==h,name
    save(HERE/'dependency_reuse_readback.json',dict(original_receipt=str(old_dep),original_receipt_sha256=sha(old_dep),files=dep['files'],version='4.6.0',new_installs=0,shared_venv_changes=0,process_only_library_paths=True))
    assert '14 passed'in(HERE/'tests_inputs_v2.log').read_text()and '27 passed'in(HERE/'tests_model.log').read_text()
    aid=read(HERE/'runtime/sdm_registration.json')['artifact']['id'];store=HERE/'runtime/sdm'
    assert read(HERE/'runtime/bench_readback.json')==[]
    with sqlite3.connect((store/'strategy_store.db').as_uri()+'?mode=ro',uri=True)as source:
        assert source.execute('SELECT count(*)FROM artifacts').fetchone()[0]==1
        assert source.execute("SELECT count(*)FROM artifacts WHERE id=?AND status='disabled'",(aid,)).fetchone()[0]==1
        assert source.execute('SELECT count(*)FROM bench_history').fetchone()[0]==0
        with sqlite3.connect(store/'strategy_store_snapshot.db')as target:source.backup(target)
    save(HERE/'process_receipts.json',dict(source_freeze=dict(session_id=59880,actual_exit_code=0),initial_test_collection=dict(session_id=86227,actual_exit_code=2,tests_executed=0),final_input_tests=dict(session_id=65729,actual_exit_code=0,passed=14),initial_learning_tests=dict(session_id=45956,actual_exit_code=0,passed=24,included_in_final_model_tests=True),final_model_learning_tests=dict(session_id=88941,actual_exit_code=0,passed=27),daily_preparation=dict(session_id=80308,actual_exit_code=0),primary_fit_and_diagnostics=dict(session_id=37905,actual_exit_code=0),actual_input_future_prefix_audit=dict(session_id=57720,actual_exit_code=0),model_clock_tree_refit_statistics_audit=dict(session_id=92055,actual_exit_code=0),distinct_final_test_cases=41,actual_accounts=0,actual_benches=0))
    owners=HERE/'owner_sources';owners.mkdir()
    for name in ['agent/backtest/loaders/alpha158_model_inputs.py','agent/backtest/loaders/alpha158_model_inputs.md','agent/backtest/loaders/source_daily_price_labels.py','agent/backtest/loaders/source_daily_price_labels.md','agent/src/quantlib/session_factor_learning.py','agent/src/quantlib/session_factor_learning.md','agent/src/quantlib/source_daily_lgbm.py','agent/src/quantlib/source_xgboost.py','agent/src/tools/factor_analysis_tool.py','agent/src/factors/factor_analysis_core.py','agent/tests/test_daily_alpha158_inputs.py','agent/tests/test_source_daily_price_labels.py','agent/tests/test_alpha158_model_inputs.py','agent/tests/test_source_daily_lgbm.py','agent/tests/test_session_factor_learning.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']:
        dst=owners/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dst)
    lines=['# Qlib日频样本与源标签：原生校准后预测拒绝','',
        '日频输入／源标签／学习时钟和模型检验均已完成。1423个历史交易日、495股、158列字段，42次真实月度重训、877个逐日预测时点、6次真实factor_analysis。来源日频样本下完整窗口仍未通过预测门槛，未进入账户收益链；新增实际账户和SQLite bench均为0。1个隔离SDM研究策略记录disabled。原34.40%年化／19.98%回撤基准和旧月度、XGBoost、Ridge、DoubleEnsemble失败全部保留。50%／25%目标尚未完成。','',
        '| 日频源标签检验 | IC均值 | IR | 正IC比例 | 有效交易日 |','|---|---:|---:|---:|---:|']
    for key,label in [('all','完整窗口'),('first_half','前半'),('second_half','后半')]:
        s=result['summaries'][key];lines.append(f"| {label} | {s['ic_mean']:.6f} | {s['ir']:.4f} | {s['ic_positive_ratio']:.2%} | {s['ic_count']} |")
    lines += ['',
        '完整窗口及前后半均需IC>0.03、IR>0.5、正IC比例>55%。未通过后不改源目标、符号、正则、树数、窗口、门槛、费用或持仓挽救；后半微小正值不是成功。止于预测门槛，未进行账户准入去重，也未宣称新有效alpha。分组诊断不含资金／费用会计，不能当作扣费年化。','',
        '## 来源与已冻结的日频合同','',
        '来源Microsoft Qlib@54355232463878d2eebb91fe0ee5fa7fa1f5976c的LightGBM Alpha158配置及LGBModel包装器，2次源码GET均200；同版本handler、loader、MIT字节复用。完整阅读模型／配置和handler源标签定义，没有声称完整Qlib SDK／CSI300日频账户／原环境复现。源码只作归档阅读；本地统计回调独立接入原生学习模块。','',
        '源标签为Ref(close,-2)/Ref(close,-1)-1，即下一XNYS收盘到再下一XNYS收盘的一个交易日收益；端点位于lag1和lag2，不是两日持有。该源定义、逐日训练样本、资格和原生成本／账户边界在新日频特征或预测之前单独冻结。旧月末样本实验没有被覆盖或改标签重报。','',
        '本地原生monthly_alpha158_inputs仍严格要求完整月末；新增daily_alpha158_inputs与它共享同一个154 Registry视图＋4个原始价格比率核心，允许实际日内月中会话日期。这里“日内月中”仅表示交易日日期，输入仍为日K线，不是盘中分钟数据。原始VWAP0仍UNKNOWN，实际只有157列有观察，未用典型价代替。','',
        '新source_daily_price_labels要求完整正价格路径、已知非普通事件不过界，未加回现金分红。以过去最近完整月度资格逐行前向传播到当日，未知资格不从未来倒填，新月明确不合格不沿用旧资格。数据仍是固定2022US495和当前版本公共价格，身份连续性、完整事件、历史首次可得限制保留。无新行情、财务、新闻、分红或公司行动采集。','',
        f"主输入形状{prepared['shape']}，原生计算float64、模型库明确存float32。与旧68个月末缓存比较{prepared['monthly_cast_parity_cells']}个cast后单元逐位一致，最大相对量化误差{prepared['maximum_relative_quantization_error']:.3g}；不声称所有原float64单元逐位相同。独立核对{prepared['verified_daily_price_labels']}个有限源标签。原价格最后两行目标未知，库截止Sep29只包含其中最后一个未知行；因此877个逐日预测、876个有未来标签的诊断日，两种计数不等同资金账户期数。",'',
        '## 原生学习与模型实现','',
        '新session_factor_learning拥有逐日数据分区和预测，训练回调仅返回统计模型。每月末重训一次，使用之前24个完整日历月（当前月不训练），其中末6个月验证、训练覆盖至少12个月。整日横截面不拆分；要求目标已成熟，训练目标不跨首个验证特征日。42次主拟合每次约18万训练行及6万验证行；没有模型错误／暖机回退。模型在下一次月末重训之前逐日推断。','',
        'SourceDailyLGBM保留来源损失、正则、列／样本采样、深度／叶数、最多1000轮和50轮验证早停。明确适配为LightGBM4.6.0、两线程、seed0/deterministic/force_col_wise、滚动24月窗口和美国固定池。原来源2008–2014固定训练、2015–2016验证与更低中国市场费用不替换本目标合同。很多模型验证早停仅保留1棵多叶树，不等于恒定预测；实际各日不同预测值至少6种。','',
        '计划只有在预测／去重通过后才测试日频Top10/drop1及同日频／预算／掩码对照，原月度账户单列参考，原USD10000、完整2023Apr3–2026Sep30窗口、无杠杆整数股、原生结算、排除全部现金分红、原标准与双倍成本保持。此条件未满足，未创建hypothesis/config/SignalEngine/backtest收益结果；注册或分组曲线不充当原生账户。','',
        '## 实际验证范围','',
        f"真实原始OHLC、价格、成交量和事件未来扰动及中途2024Dec16截断，比较{c['primary_float32_cells_compared']}个主float32输入单元（包括UNKNOWN）完全一致；逐一核对1423个日资格行。不是对整个2026输入库存逐时点重复历史首次可得认证。",'',
        f"独立还原全部42份训练／验证数组哈希及边界。三个首／中／末主模型真实独立重训，各自覆盖整段日预测均与主模型相同。首／中两个锚点真实未来特征及未成熟标签变化、历史截断，通过原生时钟再构造{v['native_clock_future_prefix_fit_calls']}个分区、重放{v['native_clock_future_prefix_prediction_days']}个预测日且主结果逐位一致；没有把这些回放计作新候选。",'',
        f"重载已保存42个模型，独立遍历{v['trees_traversed']}棵树，核对{v['prediction_cells_independently_checked']}个主预测，最大误差{v['maximum_tree_prediction_error']:.3g}；核对3504个IC观察、17520个分组NAV单元。统计按真实原生CSV解析值核对，包含原生按顺序划分并列分数的分组规则；IC按并列平均秩。分组不是实际持仓或资金收益。",'',
        '41个不同最终测试通过：14个输入／月末兼容检查和27个模型／学习时钟检查。初次测试收集因未限定测试夹具导入失败（0项执行），改为自包含夹具后通过；错误日志保留。先前24项时钟测试包含在最终27项中，不能相加。没有训练或经济失败后的参数修补。','',
        '依赖复用缓存LightGBM和已有sklearn OpenMP，仅当前进程设置库路径与线程；未安装或修改共享venv。现有独立依赖凭据逐文件哈希一致。研究窗口已多次观察，不是独立样本外；不因日频样本多而声称新增独立alpha或预期盈利。','',
        '证据：protocol.json、daily_inputs_prepared.json、prediction_freeze.json、runtime/models/native_fit_partitions.json、native_daily_records.json、results.json、daily_input_causal_verification.json、daily_models_verification.json、process_receipts.json及evidence_manifest.json。稳定SQLite快照1个disabled、0条bench。完成目录不可覆盖重跑。没有订单、部署、推送或运行服务变更。','',
        '来源：[固定Alpha158日频配置](https://github.com/microsoft/qlib/blob/54355232463878d2eebb91fe0ee5fa7fa1f5976c/examples/benchmarks/LightGBM/workflow_config_lightgbm_Alpha158.yaml)、[固定handler标签](https://github.com/microsoft/qlib/blob/54355232463878d2eebb91fe0ee5fa7fa1f5976c/qlib/contrib/data/handler.py)。']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')
    files={str(x.relative_to(HERE)):sha(x)for x in HERE.rglob('*')if x.is_file()and '__pycache__'not in x.parts and x.name!='evidence_manifest.json'and x.name not in {'strategy_store.db','strategy_store.db-wal','strategy_store.db-shm'}}
    save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,primary_model_fits=42,additional_audit_refits=3,daily_predictions=877,actual_factor_analysis_calls=6,actual_account_attempts=0,actual_benches=0,goal_complete=False))
    print('SEALED_DAILY_NATIVE_SOURCE_REJECTION',len(files),sha(HERE/'evidence_manifest.json'),flush=True)
if __name__=='__main__':main()
