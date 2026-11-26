# Qlib Double Ensemble：原生预测门槛拒绝

完成42个滚动主模型（126个子模型）、3次独立真实集成重训（另9个子模型）和6次实际factor_analysis。来源样本加权／特征采样组合没有通过冻结预测门槛，因此没有进入hypothesis/config/SignalEngine/backtest账户收益链，新增实际账户和bench均为0。1个隔离SDM研究策略记录已disabled。原34.40%年化／19.98%回撤实际基准和所有旧失败不变；50%／25%目标尚未完成。

| 分段 | 模型IC | IR | 正IC比例 | 期数 |
|---|---:|---:|---:|---:|
| 完整窗口 | -0.005301 | -0.0456 | 54.76% | 42 |
| 前半 | -0.033126 | -0.3270 | 52.38% | 21 |
| 后半 | 0.022524 | 0.1789 | 57.14% | 21 |

门槛为完整窗口及前后半均IC>0.03、IR>0.5、正IC比例>55%，并通过去重。失败后不改符号、正则、树数、样本权重、特征集合、seed、训练窗口、成本或组合权重，不截取后半申报成功。以上是预测诊断，分组曲线不是扣费资金账户，不能换算为策略年化或把未运行账户当作0%收益。

## 固定来源与原生所有权

完整阅读归档Microsoft Qlib@54355232463878d2eebb91fe0ee5fa7fa1f5976c的Double Ensemble统计模型和Alpha158基准配置，2次源码GET均200；同版本MIT许可复用。通过可重现build_vendor脚本保留MIT头和统计方法，移除Qlib SDK数据／基类接口，改为明确训练／验证／实时DataFrame。源码、build回执、本地NOTICE及修改范围全部归档。这不是原SDK、原CSI300日频账户或原环境的收益复现。原模型论文未全文读取。

新本地src.quantlib.source_double_ensemble只提供统计回调，学习时钟仍由monthly_model_scores／matured_monthly_split负责；持仓、费用、结算和资金收益不在模型里实现。不是把外部账户结果注册为原生收益。原普通LightGBM恒定预测、宽XGBoost和宽Ridge失败保持冻结；本研究区别在于来源的逐子模型样本加权和排列损失特征采样，不是修改它们的参数重试。

来源配置为3个子模型、最多28轮、SR／FS开启、alpha1=alpha2=1、SR10箱、FS5箱、decay0.5、采样率0.8/0.7/0.6/0.5/0.4、等权集成及来源全部正则／叶数／深度。明确适配包括RandomState0、特征集合按原列顺序固定、线程20改2、LightGBM4.6.0及显式seed/deterministic/force_col_wise。未搜索这些设置。
实际126个主子模型共2922棵树，单模型1–28棵；28是最大训练轮数，不能把已停止生长的模型宣称28棵。全部42期集成预测非恒定。

## 数据、标签与因果时钟

精确复用已有68个月、495股、158列输入：154个原生Registry Alpha158视图加4个原始价格比例字段，仅157列有观察，VWAP0仍全UNKNOWN，未用典型价代理，也未增加core／有效alpha定义。没有重新生成原始行情、安装共享依赖、采集财务／分红／公司行动或改变运行服务。

预测前独立核对全部33147个有效标签与名义价格端点；评估期共同20314个单元也与上一轮纠正的价格标签一致。实际19–23交易日，不是固定21行，未加回现金分红。先按同月基准合格标签计算来源CSZScoreNorm，再由原生时钟只取当时已成熟标签，原缺失／非普通事件掩码不补齐。

每期窗口24个月、末6个月验证、至少12训练月，边界重叠清理保持原生。来源配置不启用早停，验证指标仅记录、不用于调整模型；样本权重和特征采样只看训练数据。42期均真实拟合，无评估暖机或失败回退。原始公共输入、修订、身份和历史首次可得限制保留；该窗口已多次观察，滚动训练不构成整体研究独立样本外。

与158个模型输入、同掩码原基准及预先冻结缓存比较，194个面板满足至少20日期／每日至少30股票条件；无>.99重复，11个不足支持跳过。低相关不代表有效alpha，未声称覆盖所有注册定义。

## 验证、接口与工程记录

25项检查通过：5个新模型适配案例及20个已有学习时钟检查。覆盖真实SQLite以外的实际LightGBM序列化重载、样本权重变化、特征子集、重复拟合、未来实时值／验证标签不拟合系数、未知字段不回填及输入拒绝。来源当前pandas链式赋值产生10条FutureWarning，当前版本测试通过，不认证pandas3兼容性。

真实未来特征／未成熟标签扰动与历史截断共130次原生数据集构造覆盖全部42期，3个锚点独立真实重训预测逐位相同。独立解码126个已保存主模型并遍历2922棵树，核对20379条预测；重载及独立树遍历最大误差分别0、0。另核对126组真实权重及168个IC观察、840个分组NAV单元。审计只作统计对账，不生成独立资金账户。

初始LightGBM导入缺libomp；复用原项目已有sklearn OpenMP，仅为当前进程设置DYLD_LIBRARY_PATH及PYTHONPATH，未安装或修改共享venv。依赖原字节哈希、当前版本和失败预检保留。

第一版审计在核完全部模型输出后，发现基准CSV的浮点解析口径不同：审计round_trip保留的极小差异，原生factor_analysis默认pandas解析会合并部分并列值（示例2023Jul31基准不同值490→487，IC差约5.2e-6）。原生6次诊断、模型与拒绝结论未修改；v2按实际原生解析值独立对账，逐组记录精度变化，没有重训或重新调用FA。原审计失败、日志与更正脚本均保留，不冒充完全逐位原输入的基准排名。

证据：protocol.json、vendor_build_receipt.json、implementation_freeze.json、runtime/models/fit_records.json、causal_verification.json、factor_receipts.json、independent_verification.json、process_receipts.json及evidence_manifest.json。SQLite稳定快照含1个disabled记录、0条bench。没有订单、部署、推送或服务变更。完成目录禁止覆盖重跑。

来源：[固定Double Ensemble模型](https://github.com/microsoft/qlib/blob/54355232463878d2eebb91fe0ee5fa7fa1f5976c/qlib/contrib/model/double_ensemble.py)、[固定Alpha158配置](https://github.com/microsoft/qlib/blob/54355232463878d2eebb91fe0ee5fa7fa1f5976c/examples/benchmarks/DoubleEnsemble/workflow_config_doubleensemble_Alpha158.yaml)。
