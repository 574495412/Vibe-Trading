# GRU 20日价量序列：原生滚动训练进行中

这批研究扩展价量时序模型，完整结果尚未产生，未证明新有效因子或收益改善。
最近状态见 [progress_readback.json](progress_readback.json)；它是带时间的快照，
实时阶段和日志分别为 `runtime/models/current_fit.json`、`models.log`。
主任务计划42次真实月度重训、877个逐日预测；完成后才运行6次原生
`factor_analysis`，再按事前门槛决定是否进入账户链。不能以部分模型代替完整窗口。
原34.40%年化／19.98%回撤基准及所有失败保留，50%／25%目标尚未完成。

宏观／新闻研究已独立接入原生账户，完整状态见
[宏观新闻汇总](../macro_news_participation_native_20261117_v8/README.md)。本批序列
输入为20项既有价量特征；它增加时间维度，未声称已经把新闻文本纳入本模型。
宏观共同状态仍作为组合上下文，不能复制为495个股票的独立预测样本。

## 固定来源与本地扩展

固定 Microsoft Qlib@54355232463878d2eebb91fe0ee5fa7fa1f5976c 的
GRU Alpha158 YAML、`pytorch_gru_ts.py`、dataset、processor、handler、loader
及MIT许可，七个原始GET均200，11次原生DocReader完整分段读取。
对应模型是时间序列版本，不是另一个平铺特征的 `pytorch_gru.py`。
20个字段沿Alpha158原列序筛选，保留20实际XNYS日序列、两层64隐藏单元GRU、
零dropout、最终时点线性输出、Adam2e-4、MSE、梯度值裁剪3、batch800、
最多200轮／验证10轮无提升早停和最佳参数恢复。训练和验证丢弃不完整批次，
推断保留所有余数。标签为close[t+2]/close[t+1]-1，单交易日收益，
CSRankNorm使用平均百分位秩，不能把序列20日当持有期。

本地 `session_sequence_learning` 扩展原生统计回调，不计算资金账户。复用已有
Registry导出的1423日×495股×158字段银行，仅在内存选20项，不重复采集行情。
每月末用之前24完整月、最后6月验证，当前月不训练；目标必须成熟，
训练目标不得跨首验证特征日。标准化只拟合训练区间的已知资格字段。
原始缺失保留，模型输入才做训练中位数／MAD、裁剪与NaN填零。

本地固定美国池、float32字段、滚动窗口、CPU两线程／seed0／Torch2.6.0等均是
显式适配。逐股票保留真实日历槽，不依据上下文行的未来标签可得性删行／填行；
这与源DK_L DropnaLabel及ffill+bfill不同。样本沿本地日期优先顺序，不是源
instrument优先顺序。没有声称原Qlib SDK、中国股票池或其资金账户精确复现。
使用既有可读Torch缓存，仅当前进程追加依赖路径，没有安装或修改共享环境。

## 已完成的验证与仍待完成项

12个最终相关检查通过。最初2失败／10通过来自测试夹具的最小样本数和参数
数量断言，修正于真实股票拟合前，初始日志保留；统计模型规则没有变化。
合成数据直接执行归档源训练方法，4轮8个损失、10组41,537个参数和80个预测
均逐位一致。首个真实股票模型另用归档 `GRU.fit/train_epoch/test_epoch` 完整
重训：187,279训练行、60,776验证行、13轮26个损失和全部41,537参数逐位相同。
它是1次复现核验，不能算第二个研究候选或资金回测。

首个关闭模型期间19个预测日、9,367个股票预测用归档源网络独立计算完全一致，
最佳验证批次MSE及训练标准化参数也独立核对。首锚点真实未来字段扰动、
未成熟目标扰动及历史截断，经原生时钟重建输入并逐位比较预测通过；
后续模型、完整FA、后锚点因果回放和最终SQLite封存仍待主任务完成。
来源窗口已反复观察，未声称独立样本外。

若完整预测／去重准入通过，冻结后续为raw、75%原分数+25%GRU和同掩码日频
基准三种账户，各标准／双倍成本，均用原完整USD10000／固定池／整数股现金／
无杠杆／排除现金分红合同，经hypothesis/config/SignalEngine/backtest/link及
实际SQLite bench。注册与模型损失不是资金收益；当前新增资金账户／bench均0，
年化和回撤保持null。隔离SDM记录在训练时保持研究状态，终止后由主任务禁用。
注册默认decay_horizon20是非操作元数据；实际源标签单日、序列20日及条件日频
调仓分别由协议定义，不能混用。

预启动散列检查发现封存脚本读到了自己的未关闭日志；旧记录完整保留，
只排除该日志并在任何真实拟合前重新冻结，协议参数未改。研究未删除旧证据，
没有新增分红／公司行动数据请求、订单、部署或运行服务变更。

[冻结协议](protocol.json) · [实现冻结](implementation_freeze.json) ·
[源码完整规模复现](source_stock_refit.json) · [首段独立预测](available_models_audit.json)
· [原生首锚点因果回放](causal_first_anchor.json)

来源：[固定配置](https://github.com/microsoft/qlib/blob/54355232463878d2eebb91fe0ee5fa7fa1f5976c/examples/benchmarks/GRU/workflow_config_gru_Alpha158.yaml)、
[固定源训练实现](https://github.com/microsoft/qlib/blob/54355232463878d2eebb91fe0ee5fa7fa1f5976c/qlib/contrib/model/pytorch_gru_ts.py)。
