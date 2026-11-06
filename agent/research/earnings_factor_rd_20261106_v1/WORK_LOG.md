# 第二阶段工作记录

## 实际顺序

1. 阅读首阶段负结果、季度盈利输入、披露可见时钟、原公司行动账户与固定版本OpenSourceAP定义。冻结10,000美元、两候选、八对照、两成本、两权益估值口径和45期共同范围。
2. 从已冻结季度输入形成EQ、EQ/M12和共同范围控制；独立公式核验排名和目标。原现金/分配账户引擎复制到本阶段目录，事前固定资本和净售出款扣费；旧源码未修改。仅局部拦截旧执行需求文件的只读加载，使价格覆盖本轮476个代码；没有改变旧执行需求文件。
3. 新范围FMC缺支付表。Nasdaq返回空行，未当零股息。抓取StockAnalysis表，初始表头字符串不匹配未产出数据；按观察到的实际表头解析后得到15条记录，全部除息日期金额匹配冻结价格包。支付日来源及发行人抽查范围在清单中保留。加入已有审计ETF包的QUAL/MTUM数据。
4. 首次40情景，EQ和组合在CTLT停下，等权在PARA停下。保存首次账本与封条。未丢弃持有发生公司行动的股票。
5. 固定并购证据修订只识别CTLT每股63.50美元非可用应收款，未编造实际支付日。保留零应收款估值敏感性；PARA仍未知。第二次重复同40情景，不作为新策略试验计数。
6. 分别独立复核两次完整/部分账本；6项行为测试通过。标准和压力成本下两候选全期均落后SPY，登记rejected。2026已经观察过的高收益段不用于挽救全期淘汰。
7. 完成取整/费用/平均持仓诊断，未用诊断结果改参数。隔离运行官方研究登记接口，读回两个rejected记录；网络外连为零，urllib3的本地IPv6探测也被审计拦截。
8. 复核16项协议输入、58项继承输入和527项季度封存文件；最终只读检查现有模拟服务和受保护发布。输出报告与完成清单。

## 关键命令

均从仓库根目录执行。首次形成和历史登记目录已存在，不应覆盖；本地完整输入是先决条件。

```sh
.venv/bin/python agent/research/earnings_factor_rd_20261106_v1/prepare.py
.venv/bin/python agent/research/earnings_factor_rd_20261106_v1/verify_formation.py
.venv/bin/python agent/research/earnings_factor_rd_20261106_v1/run_v1.py --output /tmp/eq-reproduction-v1-new
.venv/bin/python agent/research/earnings_factor_rd_20261106_v1/run.py --output /tmp/eq-reproduction-v2-new --complete-ctlt
.venv/bin/python agent/research/earnings_factor_rd_20261106_v1/verify_accounts.py --results /tmp/eq-reproduction-v2-new
.venv/bin/python -m pytest -q --import-mode=importlib --disable-socket agent/research/earnings_factor_rd_20261106_v1/test_formation.py agent/research/earnings_factor_rd_20261106_v1/test_execution.py
```

现有封存目录的分析入口为`analyze.py`，固定读取`runs/v2_ctlt`，顶层摘要已存在时会拒绝覆盖；如需重新分析，应先在独立副本中调整输出位置。`prepare.py`拒绝覆盖原协议；`run.py`拒绝已存在输出。`run_v1.py`是修订前代码快照，不等于新的结果。

独立核验不代表完整原生经纪执行、原作者收益复现、全市场样本外验证或新的模拟盈利。新候选没有通过经济条件，停止其准入并保存失败是本阶段确定决定。
