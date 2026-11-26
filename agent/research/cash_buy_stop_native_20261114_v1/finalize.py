"""Seal completed engineering checks without promoting a stock strategy."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = HERE.parent / 'turtle_source_native_20261114_v1'
def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p, x): Path(p).write_text(json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False)+'\n')

def main():
    assert not (HERE/'evidence_manifest.json').exists()
    assert not (SOURCE/'evidence_manifest.json').exists()
    r = read(HERE/'native_results.json'); v = read(HERE/'independent_verification.json')
    assert r['status']=='complete' and len(r['cases'])==4
    assert v['actual_completed_runs']==v['actual_initial_bench_rows']==4
    assert v['synthetic_funded_rows_checked']==16 and v['synthetic_fills_independently_checked']==12
    assert not v['new_alpha_return_evidence'] and v['source_Turtle_strategy_accounts']==0
    assert read(HERE/'test_receipt.json')['passed']==96
    frozen=read(HERE/'implementation_freeze.json')
    for key in ['owner_hashes','input_hashes']:
        for p,h in frozen[key].items(): assert sha(p)==h,p
    for p,h in read(HERE/'test_receipt.json')['source_hashes'].items(): assert sha(p)==h,p
    for receipt in read(SOURCE/'source_receipts.json')+[read(SOURCE/'mirror_source_receipt.json')]:
        assert sha(receipt['path'])==receipt['sha256']
    chunks=read(SOURCE/'native_mirror_chunks.json')
    assert len(chunks)==10 and all(x['result']['status']=='ok' and not x['result']['truncated'] for x in chunks)
    assert read(SOURCE/'native_document_receipt.json')['status']=='error'
    save(SOURCE/'rule_card.json',dict(
        primary_source='TradingBlox-hosted Original Turtle Rules PDF',
        primary_pdf_sha256=sha(SOURCE/'references/OriginalTurtleRules.pdf'),
        mirror='Author-authored OriginalTurtles.org text mirrored by Kagels; different pagination and layout; full equivalence not certified',
        native_primary_extraction='ERROR: scanned pages and no native OCR; retained',
        local_vision_ocr='Two failed exit133 attempts; no OCR text produced; retained',
        native_mirror_nontruncated_calls=10,native_mirror_page_coverage='1-38',
        mirror_manual_read_pages=['1-4','17-38'],
        primary_visual_checked_pdf_pages=[1,7,8,10,13,14,16,17,20],
        cross_checked_rules={
            'N':'True range=max(H-L,H-previous_close,previous_close-L); N=(19*previous_N+TR)/20; initial20TRmean',
            'units':'1% notional account/(N*dollars_per_point)',
            'limits':'4 units single market;6 close correlation;10 loose correlation;12 same direction',
            'entries':'System1 one-tick20day breakout with preceding hypothetical winner skip and55day fallback; System2 all one-tick55day breakouts',
            'adds':'Half N from last actual fill; up to4 units; gaps and actual prices matter',
            'protection':'2N initial stop; earlier stops raised half N on additions; gap/skid may leave different unit stops',
            'exits':'Opposite10day System1/20day System2 breakout, all units, intraday observation',
        },
        unresolved_source_contracts=['Weekly Monday N/unit sheets not available','Annual notional-account reference chosen subjectively; source10%loss/20%notional reductions need explicit stock adaptation','Original watched-trigger limit-order tactics are not certified by modeled stop-market fills','Original futures/short universe and risk groups differ from fixed unlevered cash-equity contract'],
        native_remaining_gaps=read(HERE/'protocol.json')['remaining_full_Turtle_gaps'],
        new_source_strategy_accounts=0,new_factor_analysis_calls=0,calendar_cagr=None,max_drawdown=None,goal_complete=False))
    (SOURCE/'README.md').write_text('''# Turtle source and native capability checkpoint

The original TradingBlox catalogue/PDF and an author-authored text mirror are preserved with URL, capture and SHA receipts. Native primary extraction failed because the 27-page PDF is scanned. Both local Vision OCR attempts failed (exit133); no extracted text was fabricated. The mirror has different layout/pagination: ten native nontruncated calls cover all38pages. Manual reading covered pages1–4 and17–38, with nine original PDF images checked for core rules. Full-document equivalence is not certified.

`rule_card.json` records the checked sizing, breakout, unit-addition, stop and exit rules plus unresolved source contracts. The original examples require actual-fill-based additions and potentially different stops for different units after gaps. The separate native buy-stop extension is an execution primitive only; it does not implement a complete Turtle strategy.

Weekly source unit sheets, notional-account conventions, unlevered stock adaptation, pyramiding, per-unit stops and correlated-group limits remain unresolved or unsupported. Zero new Turtle accounts or factor-analysis calls; no new strategy CAGR/DD and no source return replication. Preserve all scanned sources, failed extraction logs, mirror receipts and rendered images. Research only; no orders or service changes.
''')
    (HERE/'README.md').write_text('''# Native buy-stop engineering checkpoint

Local native `cash_day_orders` now accepts prior-close `buy_stop` intents for the next master session. A touched trigger fills at max(open,trigger), then native adverse slippage and commission; whole-share intent, risk/cash budgets, settlement and available cash remain binding. Protection may be a fixed stop or a distance from the actual slipped fill. Opening sells, including gap-triggered sell stops, precede opening buys; intraday touches follow. Sale proceeds remain locked by the native account.

Ambiguous same-bar intraday entry/protection defaults to rejection before cash commitment. An explicit prior-close `entry_then_stop` option records a conservative modeled chronology and both fills; daily OHLC cannot certify the actual path. Gap-open entry is unambiguous. Adding to an already-held campaign is still unsupported, as are Turtle per-unit pyramids/stops and correlation limits. This is a local extension, not upstream functionality or a complete source strategy.

96 relevant checks pass:29new buy-stop cases,37existing day-order cases and30global-account regressions. Four actual hypothesis/config/SignalEngine/backtest/link lifecycles produced four actual SQLite initial benches, with all isolated artifacts disabled. Two are synthetic engineering fixtures, not alpha accounts. Independent verification checks16daily funded rows and12fills (maximum NAV error1.14e-13). The other two rerun unchanged full-window baseline standard/stress accounts; all seven principal financial files per account are byte-identical to the prior runs.

Baseline actual-calendar net CAGR/DD remains34.40%/19.98% standard and32.88%/20.33% stress under the original2023-04-03–2026-09-30 USD10k unlevered whole-share price-only contract,0.3% commission with USD1minimum and0.1% slippage. The synthetic fixture returns are not strategy evidence. Zero new Turtle strategy accounts, factors or accepted alphas; the50%/25% goal remains incomplete. No orders, deployment or service changes.

Evidence: `protocol.json`, `implementation_freeze.json`, `test_receipt.json`, `native_results.json`, `independent_verification.json`, actual isolated runtime artifacts and `evidence_manifest.json`.
''')
    for directory in [SOURCE,HERE]:
        target=directory/'evidence_manifest.json'
        files=sorted(p for p in directory.rglob('*') if p.is_file() and p!=target and '__pycache__' not in p.parts and not p.name.endswith(('-wal','-shm')))
        save(target,dict(sealed_at=datetime.now(timezone.utc).isoformat(),repository_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),files={str(p):sha(p) for p in files},native_Turtle_accounts=0,new_accepted_factors=0,new_alpha_return_evidence=False,goal_complete=False,production_eligible=False,orders=0,services_changed=False))
        print('SEALED',directory.name,len(files),sum(p.stat().st_size for p in files),sha(target),flush=True)
    for directory in [SOURCE,HERE]:
        for p,h in read(directory/'evidence_manifest.json')['files'].items(): assert sha(p)==h,p

if __name__=='__main__': main()
