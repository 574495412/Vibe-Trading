# Markov来源集成预检失败，非经济结论

已固定QuantConnect最终756收盘/755收益两状态MarkovRegression来源、现有SPY调整价缓存与模型/账户规则。48项检查通过，但真实单日派发时，日历边界未覆盖源数据未来尾部，造成875次DateOutOfBounds。2026-09-29/30实际完成两次真实MLE拟合；原input_admission中的877 fit attempts实为派发数，详见preflight_adjudication.json。

原生进程已自然结束0，0资金账户/0bench，未查看策略收益。后续单独版本只修复日历范围/执行前缀校验，补未来尾部回归并比对两条原有效拟合，不更改模型、费用、窗口、状态解释或门槛。原代码、日志、拟合和冻结文件保留。GitHub commit API403未重试，源码依独立取得官方文档字节SHA固定，不声称commit验证。
