"""Seal a source/data feasibility rejection; no native account was attempted."""
from datetime import datetime,timezone
from pathlib import Path
import shutil
from capture import HERE,ROOT,sha,save
from inspect_source import read


def main():
 assert not(HERE/'evidence_manifest.json').exists()
 r=read(HERE/'results.json');v=read(HERE/'verification.json');p=read(HERE/'protocol.json')
 assert r['actual_accounts']==r['actual_benches']==0 and v['status']=='verified_public_source_gate_failure'
 receipt=read(HERE/'process_receipts.json');assert all(value['actual_exit_code']==0 for value in receipt.values())
 for path,h in p['owners'].items():assert sha(path)==h,path
 documents=read(HERE/'native_document_readback.json')
 assert len(documents)==r['native_DocReader_calls']==5
 lines=['# NAAIM持仓调查：公开来源与完整历史未获准入','',
  '本批只完成来源／数据可行性核查，没有制定或运行交易策略。公开表131周（2024-02-14至2026-08-12），'
  '图表130周（截止2026-08-05），共享130个均值全部相同，但图表晚一周。'
  '原完整42个月末决策窗口为2023年3月至2026年8月；即便虚设零公布延迟、无限陈旧容忍，最多只能覆盖31个月，'
  '低于预先写入直采协议的36个月最低覆盖。这个乐观上界不是可交易的历史状态。','',
  '官网当前明确公开页面延迟三个月，完整二十余年历史及及时数据供订阅访问。FAQ写“Beginning August 1”，'
  '但未明确实施年份，不能仅从当前版权年推断2026年的历史可用性切换。周三是调查日期，不是经认证的公布时间；'
  '本批未构建任何真实可交易状态。公开表缺少原2023年整段前史，不能靠填零、前值或缩短账户窗口补足。','',
  '2018年NAAIM官方通讯的已发现原始URL直采404，因此没有从搜索摘要恢复其中自适应再平衡的公式、持仓或收益。'
  '这不证明该文或完整数据在所有渠道不存在。本次没有登录、购买订阅、请求受限接口或更改公开图表参数获取新数据。','',
  '本次脚本6次GET：5个200公开页面、1个404通讯原始URL，共371740字节，另有此前浏览发现，不能把脚本计数当作全部网络发现请求。'
  '5次原生DocReader完整人类可读文本摄取，原始HTML与公开图表内嵌数据均SHA归档。'
  '独立HTMLParser／Decimal核对131个日期、917个表格数值和130个图表／表格共享均值。'
  '源图伴随S&P500展示序列没有用于账户、指数比较或挑选策略。','',
  '研究遵循原生macro-analysis与strategy-dev-manager来源准入边界。若以后取得完整、时间可核查的数据，'
  '才扩展原生输入、验证发布时间并冻结策略，通过hypothesis/config/SignalEngine/backtest/link/实际SQLitebench链判断收益。'
  '共同市场调查不是495个独立股票样本，不新增Registry／FA。','',
  '本批0真实宏观状态、0SDM策略记录、0hypothesis／资金账户／SQLitebench，年化及最大回撤均null。'
  '原基准14份财务文件散列完全一致，34.40%／19.98%原基准及全部失败保留；50%／25%目标尚未完成。'
  '当前公开来源限制仅阻止这项调查进入资金研究，不代表其他在运行的原生研究停止。'
  '没有新增个股行情、SEC、分红公司行动请求、订单、部署或服务变更。','',
  '发现阶段已经看过公开网页，覆盖门槛沿用前批持仓研究的36/42规则；这不是盲测或独立样本外。'
  '抓取当前历史值也不是历史首次公开／修订版本认证。未因31个月覆盖而放宽准入。','',
  '[结果](results.json) · [来源诊断](source_diagnostics.json) · [独立核对](verification.json)'
  ' · [直采协议](protocol.json) · [请求回执](source_receipts.json) · [证据清单](evidence_manifest.json)','',
  '来源：[NAAIM官方说明](https://naaim.org/programs/naaim-exposure-index/)、'
  '[官方FAQ](https://naaim.org/programs/naaim-exposure-index/faqs/)、'
  '[公开表](https://index.naaim.org/embeddable/table)、[公开图](https://index.naaim.org/embeddable/chart)。']
 (HERE/'README.md').write_text('\n'.join(lines)+'\n')
 files={str(q.relative_to(HERE)):sha(q) for q in HERE.rglob('*') if q.is_file() and '__pycache__' not in q.parts and q.name!='evidence_manifest.json'}
 save(HERE/'evidence_manifest.json',dict(sealed_at=datetime.now(timezone.utc).isoformat(),files=files,source_GETs=6,
    native_DocReader_calls=5,actual_accounts=0,actual_benches=0,goal_complete=False))
 print('SEALED_NAAIM_SOURCE_NOT_ADMITTED',len(files),sha(HERE/'evidence_manifest.json'),flush=True)

if __name__=='__main__':main()
