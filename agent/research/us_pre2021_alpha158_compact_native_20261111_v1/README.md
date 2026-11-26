# 精简 Alpha158 扩展：未通过跨时段预测验证

在原三因子中加入9项事前固定的Alpha158特征，仍使用原Ridge alpha=0.05、无截距、最近24个月／至少12个月成熟标签、Top10、月度最多替换1只、USD10000现金账户。12项经济特征及10项缺失指示变量分别记录，不能称为22个经济因子。

新增趋势：ROC20、ROC60、MA20；波动：STD20、STD60、WVMA20；量价：VMA20、CORR20、CORD20。方向和系数只从当时已结束的标签学习，未按全样本IC挑方向或调参数。

|窗口|评分|平均IC|IR|正IC比例|月数|
|---|---|---:|---:|---:|---:|
|early/all|full|0.012292|0.0750|58.33%|24|
|early/all|learned|-0.034849|-0.2299|45.83%|24|
|later/all|full|0.019706|0.1445|66.67%|45|
|later/all|learned|0.026550|0.2352|60.00%|45|
|early/supporting_fitted_months|full|0.048463|0.2570|66.67%|12|
|early/supporting_fitted_months|learned|-0.045819|-0.2647|41.67%|12|

冻结预测门槛为IC>0.03、IR>0.5、正IC比例>55%，新组合未通过。早期全窗口含12个月原分数暖机回退，单独列出12个真正训练月份，仍是负IC。

共8次实际原生尝试：4个原组合成功账户／4条initial bench；4个新增组合均中止／0 bench。前期实际持有TWTR遇到既有未支持终止事件，后期实际持有SPGI遇到未确认股东权利的价格调整因子。新增组合的完整收益全部UNKNOWN，不计算失败前缀的年化收益，也不把它当成零收益。

|原组合复跑窗口|成本|日历年化|最大回撤|
|---|---|---:|---:|
|early|standard|18.77%|-20.14%|
|early|stress|16.52%|-21.32%|
|later|standard|27.55%|-27.26%|
|later|stress|25.10%|-27.86%|

4个成功对照的NAV、收益与回撤精确一致，成交、交易、持仓、目标、现金和行动6类文件与既有基线逐字节一致。独立SPY沿用同合同已封存账户，不计入新增bench。

![仅画完成的原生账户](native_results.png)

原生Registry计算9项特征；88次主诊断及2次真正训练月份补充诊断，共90次factor_analysis，逐期Spearman独立复算。成交量新来源起点不向前拼接，8条重复诊断中的无可用截面月份明确跳过，原始缺失保留。5项学习时钟／缺失测试及54项源公式测试通过。57次拟合的独立正规方程系数最大误差约2.70e-13；扰动未结束标签和未来价量、截断未来历史均不改变过去预测。

本轮新增行情、分红和事件下载均为0；仅固定下载1份Qlib源代码，另复用已有3份源文件。已有事件缺口继续保留。该候选在预测端已失败，不为其追补事件数据或重调标签、系数、阈值。

Qlib源代码：[Alpha158公式](https://raw.githubusercontent.com/microsoft/qlib/54355232463878d2eebb91fe0ee5fa7fa1f5976c/qlib/contrib/data/loader.py)、[Ridge基准配置](https://raw.githubusercontent.com/microsoft/qlib/54355232463878d2eebb91fe0ee5fa7fa1f5976c/examples/benchmarks_dynamic/baseline/workflow_config_linear_Alpha158.yaml)。采用本项目原生Registry／explicit组合／SignalEngine／hypothesis／config／backtest／bench链；属于本地月度美股研究，不是原Qlib CSI300流程或收益复现。

固定2020年末505股、已观察历史与条件化行情，不构成独立样本外。未支持事件使完整经济比较不可识别，经济门槛属于未证明，而非已知负收益。所有本地研究克隆停用，无订单或部署。

下一项值得核对的是预测周期与实际持有周期的匹配：现有成功对照的平均已平仓持有约125–140个日历日，而本轮标签为次月。仅将此记录为新的诊断问题，不用改变本轮标签救回失败候选。
