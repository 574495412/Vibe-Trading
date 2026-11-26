# MomRev原始输入别名失败记录

原生Registry及15次factor_analysis完成；31项检查通过。随后6次原生账户尝试均在LocalLoader加载前失败，served symbols为空，无任何完整净值或bench。旧CSV本来含score_monthly_blend，新MomRev字段又映射到同名目的列，造成重复列，触发一维Series转换错误。

这是我的输入接线错误；不是MomRev策略经济失败或零收益。全部原始协议、503份CSV、因子数值、15份诊断、6次hypothesis/config/scaffold/注册/实际backtest失败/state及stdout/stderr均保留，7个隔离克隆已禁用。

后续v2只改唯一字段绑定，保留全部CSV字节、数值、窗口、费用、权重、原始失败及诊断；不是新因子或重算15次FA。详见[更正研究](../us_momrev_bridge_native_20261113_v2/README.md)。
