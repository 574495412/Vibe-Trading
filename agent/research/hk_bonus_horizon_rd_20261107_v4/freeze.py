"""Freeze research questions and the public-evidence/private-custody boundary."""
from common import HERE,PRIOR,DATA,read,save,sha

p=read(PRIOR/'protocol.json')
p.update(version=4,objective='Native pending bonus entitlements and holding-period/start-phase/time-window sensitivity; research only',
    native_accounts='469 frozen cases: full320 + train64 + replay64 + ETF controls12 + bonus/cash valuation ablations8 + strict guard1. Four isolated native stores.',
    windows={'full':{'start':'2021-01-04','preload':'2020-12-31','end':'2026-09-30','horizons':[5,10,21,42,63]},
             'train':{'start':'2021-01-04','preload':'2020-12-31','end':'2023-12-29','horizons':[63]},
             'replay':{'start':'2024-01-02','preload':'2023-12-29','end':'2026-09-30','horizons':[63]}},
    execution_offsets='0 and floor(h/2), including initial cash until first scheduled offset execution; account periods unchanged',
    bonus_contract='Evidenced1:20 entitlement from pre-ex holdings. Preserve parent inventory/cost basis. Keep bonus as a nontradable equity receivable with no custody delivery date, no odd-lot sale or fractional cash. Positive integral entitlements only. Mark gross at observed open/close or zero, never spendable. Later economic dividends on the pending units require observed public issuer issuance evidence. These are conditional valuation bounds, NOT proof of broker delivery or a fully liquidated account.',
    bonus_event={'symbol':'0003.HK','kind':'bonus','date':'2021-06-04','priority':2,
        'source':'https://www.hkex.com.hk/-/media/HKEX-Market/Services/Circulars-and-Notices/Participant-and-Members-Circulars/SEHK/2021/PMI2021070_e.pdf',
        'notice_date':'2021-06-03','record_date':'2021-06-10','bonus_numerator':1,'bonus_denominator':20,
        'hk_bonus_entitlement_contract':True,'custody_status':'unconfirmed','custody_delivery_date':None,
        'fractional_policy':'reject_nonintegral','dividends_from':'2021-06-22','rights_notice_date':'2021-06-21',
        'rights_source':'https://www.towngas.com/media/getattachment/ea800399-35cc-4d22-b1cf-f4b9e339e2ff/E_Next-Day-Disclosure-Return_20210621.pdf'},
    bonus_valuation='Main grid ties bonus gross/zero valuation to existing cash claim case;8 lowvol63 gross-cash/zero-bonus ablations separate bonus valuation effect.',
    analysis='280 native factor_analysis requests:5h x2 nonoverlap offsets x4 policies x7 slices; bonus label windows censored; all underlying TRI and nominal quotes unchanged.',
    comparison='Full/reinitialized train/reinitialized replay native accounts plus continuous account subsegments; no temporal split is independent OOS. Net daily observed-state attribution and per-session log returns, not synthetic stage accounts.',
    prior_campaign=PRIOR.name,prior_protocol_sha256=sha(PRIOR/'protocol.json'),prior_results_sha256=sha(PRIOR/'results.json'),
    economic_delivery_unknown=True,orders_enabled=False,deployment=False,shards=4)
p.pop('repair_keys',None)
p['limitations'] += ['Public issuer allotment and planned listing/posting are not an account custody record',
    'Pending bonus rights remain unsold at the terminal date, even if parent inventory is closed; NAV bounds are not fully liquidated returns',
    'Whole-share entitlements are not board lots; no unsupported odd-lot sale or custody transfer is generated',
    'Actual broker fractional allocation remains UNKNOWN when entitlement is nonintegral',
    'Realized parent-trade PnL retains original cost basis; use whole-account NAV, not trade win rate, to evaluate bonus cases',
    'Four native processes use separate hypothesis/strategy stores; no shared live/paper service state']
assert not (HERE/'protocol.json').exists()
save(HERE/'protocol.json',p)
save(HERE/'completion_requirements.json',{'requirements':[
 {'id':'bonus_evidence','proof':'source_review.json, issuer identity/ex-date/ratio/fraction/actual issuance, explicit missing custody evidence'},
 {'id':'native_extension','proof':'native bonus contract, rejection/causality/cash/inventory tests and full native guarded/conditional examples'},
 {'id':'frozen_research','proof':'protocol.json,405 grid receipts, native Registry/factor_analysis, all4 actual bench stores'},
 {'id':'account_evidence','proof':'independent full fills/target/cash/bonus-right/NAV/bench audits, failure preservation and entry-offset/window checks'},
 {'id':'conclusions','proof':'costs, horizons, observed regimes, interval and entry-phase stability, exposure/benchmark/multiple-testing limits; no independent OOS or deployment claim'}],
 'complete':False})
