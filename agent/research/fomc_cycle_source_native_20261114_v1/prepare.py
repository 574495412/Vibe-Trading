"""Freeze source-specific native adaptation before any phase/account output."""
from datetime import datetime,timezone
from pathlib import Path
import ast,hashlib,json,shutil

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,x):(HERE/n).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not(HERE/'protocol.json').exists()
    receipts=read(HERE/'source_receipts.json')+read(HERE/'github_source_receipts.json')
    for r in receipts:assert r['status']==200 and sha(r['path'])==r['sha256']
    chunks=read(HERE/'native_paper_chunks.json');assert len(chunks)==27 and all(x['result']['status']=='ok'and not x['result']['truncated']for x in chunks)
    pin=read(HERE/'source_pin.json');assert pin['commit']=='4c558f99d0353e9cdb84834aad8bfa9922559e26'
    pin.update(file_header_license='GPL version3 or later',github_metadata_license_missing_not_no_license=True,complete_reference_R_source_read=True,paper_method_pages_read='5-8',paper_visual_pages_checked=[5],full_paper_read=False)
    save('source_pin.json',pin)
    refs=read(HERE.parent/'hrp_allocation_native_20261113_v1/results.json')['accounts'][:2]
    assert [r['cost']for r in refs]==['standard','stress']
    prior=Path(refs[0]['run_dir']);tree=ast.parse((prior/'code/signal_engine.py').read_text())
    monthly=next(ast.literal_eval(n.value)for n in tree.body if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='EXPOSURE_BY_EXECUTION'for t in n.targets))
    assert len(monthly)==42
    save('protocol.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),stage='Before new native cycle states and all new accounts',
        source='CieslakMorseVissingJorgensen author2018draft plus ReturnAndRisk2015GPL3+reference;not executed',source_commit=pin['commit'],
        policies=dict(baseline='Exact original monthly adaptive account;no extra calendar',calendar_control='Original adaptive budget on monthly and cycle-phase transition sessions;no calendar direction',mean_budget='0.75times original adaptive budget on same expanded execution calendar',cycle_blend='Half original adaptive sleeve plus half source even-cycle sleeve:adaptive*(0.5+0.5*even)',cycle_only='Source even-cycle timing applied to adaptive stock basket:adaptive*even;flat odd'),
        timing='Completed actual priorXNYSclose cycle state,next-session open execution;no negative shifts or sameclose fill hacks',
        stock_selection='Original fixed2022US495 plus8execution successors;original monthly strength and actual-held Top10/drop1. Nonmonthly resizing retains actual funded notional proportions;flat reentry latestknown monthly Top10',
        execution_calendar='Original42monthlies plus first/nextsession after source phase changes;the expanded calendar controls use identical dates',
        unknown='Source outside-6..33or unavailable state keeps original adaptive gross in all new policies;never extrapolate a phase',
        source_differences=['Original broadmarket ETF/excessTbill and dailyclose timing are not reproduced','Native fixedstock basket,original monthly selection,actualcashfunding and nextopen timing are explicit adaptations','Cycleblend50/50andmeanbudget75%are fixed before outcomes,not source author optimized weights','New lower gross may be0.25in blend and0in cycleonly;unlevered original financial contract unchanged','Calendar pages are current captures of dated original announcements;not historical-feed firstseen certification'],
        financial_contract=dict(capital=10000,start='2023-04-03',end='2026-09-30',commission=.003,minimum_fee=1.,slippage=.001,stress='all2x',whole_shares=True,leverage=1,cash_dividends='all_excluded',settlement='original_native'),
        references=[r['url']for r in receipts],monthly=monthly,baseline_references=refs,
        cases=10,costs=['standard','stress'],new_factor_analysis_calls=0,reason_no_FA='Common market timing signal is not a cross-sectional factor;unchanged baseline factor scores',
        no_rescue='No phase/sign/window/sleeve/stockpool/threshold/cost/calendar/budget retuning after outcomes;retain failed and UNKNOWN accounts',
        goal=dict(calendar_cagr_gte=.5,max_drawdown_gte=-.25),independent_OOS=False,goal_complete=False,production_eligible=False,orders=0,services_changed=False))
    tests=HERE/'tests_final.log';assert '57 passed'in tests.read_text()
    save('test_receipt.json',dict(passed=57,source_and_existing_state_checks=True,log_sha256=sha(tests),new_test_cases=29,existing_cases=28,initial_log_preserved=True,state_interface_review_correction=True))
    print('PROTOCOL_FROZEN',len(monthly),10,sha(HERE/'protocol.json'),flush=True)

if __name__=='__main__':main()
