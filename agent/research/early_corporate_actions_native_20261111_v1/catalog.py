"""Recover early publisher rows without inferring legal shares from price factors."""
from pathlib import Path
from datetime import datetime
from decimal import Decimal
import re
import pandas as pd
from common import HERE, read, save, sha

def day(value, fmt):
    try:
        return datetime.strptime(value.strip(), fmt).date().isoformat()
    except (ValueError, AttributeError):
        return None

def main():
    study = HERE.parent
    nominal_path = study / 'broad_price_units_20261105_v1/nominal_price_candidates.parquet'
    release_path = study / 'broad_price_units_20261105_v1/release_subset.parquet'
    inventory_path = study / 'broad_price_units_20261105_v1/unit_inventory.json'
    inventory = read(inventory_path)['members']
    members = list(pd.read_csv(study / 'high52_momentum_native_20261106_v1/inputs/US/total_return.csv', nrows=0).columns[1:])
    symbols = {s[:-3] for s in members}
    label_to_symbol = {v['package_label']:s for s,v in inventory.items() if s in symbols}
    raw = pd.read_parquet(release_path)
    raw = raw.loc[raw.ticker.isin(label_to_symbol) & raw.date.between('2021-01-01','2022-12-31')].copy()
    raw['symbol'] = raw.ticker.map(label_to_symbol) + '.US'
    split_rows = raw.loc[raw.stock_splits.notna() & ~raw.stock_splits.isin([0,1])]
    dividends = raw.loc[raw.dividends.gt(0)]
    nominal = pd.read_parquet(nominal_path, columns=['historical_symbol','date','unit_factor_numerator','unit_factor_denominator'])
    nominal.date = pd.to_datetime(nominal.date)
    units = {(r.historical_symbol + '.US',str(r.date.date())):Decimal(r.unit_factor_numerator)/Decimal(r.unit_factor_denominator) for r in nominal.itertuples() if '2021-01-01' <= str(r.date.date()) <= '2022-12-31'}
    hashes = {str(p):sha(p) for p in [nominal_path,release_path,inventory_path]}
    published = {}
    # Same publisher-unit research model as the existing 2023+ source owner;
    # it adjusts CASH units only and never grants shares. Ambiguous known
    # fractional/reverse split histories are withheld from this fallback.
    adjustments = read(study / 'broad_price_units_20261105_v1/normalization_plan.json')['adjustment_histories_as_published']
    fallback = {}
    # One frozen owning publisher capture per security; no ticker alias guess.
    owner = study / 'broad_trend_combinations_20261105_v1'
    for symbol in sorted(symbols):
        path = owner / 'nasdaq_capture' / (symbol + '_dividends.json')
        if not path.exists():
            continue
        receipt_path = path.with_suffix('.receipt.json')
        if receipt_path.exists():
            receipt = read(receipt_path)
            assert sha(path) == receipt['sha256'], path
            hashes[str(receipt_path)] = sha(receipt_path)
        hashes[str(path)] = sha(path)
        response = read(path)
        for row in ((response.get('data') or {}).get('dividends') or {}).get('rows') or []:
            ex = day(row.get('exOrEffDate'),'%m/%d/%Y')
            if not ex or not '2021-01-01' <= ex <= '2022-12-31' or row.get('type') != 'Cash' or row.get('currency') not in [None,'USD']:
                continue
            amount = Decimal(row['amount'].replace('$','').replace(',',''))
            pay = day(row.get('paymentDate'),'%m/%d/%Y')
            if pay and pay < ex:
                pay = None
            published.setdefault((symbol+'.US',ex),[]).append({'amount':str(amount),'pay_date':pay,'declaration_date':day(row.get('declarationDate'),'%m/%d/%Y'),'source':str(path),'source_sha256':sha(path),'publisher':'NASDAQ_CURRENT_HISTORY_UNSCALED_AMOUNT_CONTRACT','raw':row})
    for path in sorted((owner / 'stockanalysis_web').glob('batch_*.json')):
        batch = read(path)
        parts = batch['result'].split('--------------------------------------------------------------------------------')
        assert len(parts) == len(batch['symbols'])
        hashes[str(path)] = sha(path)
        for symbol, text in zip(batch['symbols'], parts):
            if symbol not in symbols or symbol in {'GE','WRB','RJF'}:
                continue
            for line in text.splitlines():
                match = re.match(r'L\d+: ([A-Z][a-z]{2} \d{1,2}, \d{4})\s*\|\s*\$([\d.,]+)\s*\|\s*([^|]+)\|\s*([^|]+)',line)
                if not match:
                    continue
                ex_s, amount_s, record_s, pay_s = match.groups()
                ex = day(ex_s,'%b %d, %Y')
                if not ex or not '2021-01-01' <= ex <= '2022-12-31':
                    continue
                multiplier = Decimal(1)
                leads = []
                for e in adjustments.get(symbol,[]):
                    ratio = Decimal(e['numerator']) / Decimal(e['denominator'])
                    if ex < e['date'] <= '2026-11-04' and ratio >= 2 and ratio == int(ratio):
                        multiplier *= ratio
                        leads.append(e)
                amount = Decimal(amount_s.replace(',','')) * multiplier
                pay = day(pay_s,'%b %d, %Y')
                if pay and pay < ex:
                    pay = None
                fallback.setdefault((symbol+'.US',ex),[]).append({'amount':str(amount),'pay_date':pay,'declaration_date':None,'source':str(path),'source_sha256':sha(path),'publisher':'STOCKANALYSIS_SPLIT_ADJUSTED_CASH_INTEGER_FORWARD_MODEL_AS_EXISTING_OWNER','source_cash_amount':amount_s,'cash_unit_multiplier':str(multiplier),'unit_leads_not_share_entitlements':leads,'source_line':line})
    for key, values in fallback.items():
        if key not in published:
            published[key] = values
    rows, native = [], []
    for r in dividends.itertuples():
        ex = str(r.date.date())
        key = r.symbol, ex
        candidates = published.get(key,[])
        # Exact publisher components are retained; conflicting duplicate tables
        # or vendor-only events stay explicit unknowns rather than paid cash.
        unique = {(x['amount'],x['pay_date']) for x in candidates}
        if candidates and len(unique) == len(candidates):
            for candidate in candidates:
                native.append({'symbol':r.symbol,'date':ex,'kind':'dividend','amount':float(Decimal(candidate['amount'])),'pay_date':candidate['pay_date'],'source':candidate['source'],'early_publisher_cash_contract':candidate['publisher'] + '; source-vintage/unit/broker-payment certification not supplied'})
            status = 'PUBLISHER_CASH_CONDITIONAL'
        else:
            native.append({'symbol':r.symbol,'date':ex,'kind':'unsupported','terminal':False,'reason':'EARLY_CASH_DISTRIBUTION_AMOUNT_OR_PAYMENT_SOURCE_UNRESOLVED','source':str(release_path)})
            status = 'UNRESOLVED_FAIL_IF_HELD'
        rows.append({'symbol':r.symbol,'date':ex,'vendor_amount':float(r.dividends),'vendor_source':r.source,'price_multiplier_diagnostic_only':str(units[key]),'vendor_times_price_factor_NOT_ENTITLEMENT':str(Decimal(str(r.dividends))*units[key]),'published':candidates,'status':status})
    adjustments = []
    for r in split_rows.itertuples():
        ex = str(r.date.date())
        adjustments.append({'symbol':r.symbol,'date':ex,'vendor_price_factor':float(r.stock_splits),'source':str(release_path),'legal_share_ratio':None,'status':'PRIMARY_LEGAL_TERMS_REQUIRED'})
        native.append({'symbol':r.symbol,'date':ex,'kind':'unsupported','terminal':False,'reason':'EARLY_VENDOR_PRICE_ADJUSTMENT_NOT_LEGAL_ENTITLEMENT','source':str(release_path),'vendor_price_factor':float(r.stock_splits)})
    hashes[str(Path(__file__))] = sha(__file__)
    save(HERE/'catalog.json',{'source_hashes':hashes,'members':members,'ordinary_cash_rows':rows,'price_adjustments':adjustments,'native_events':native,'unmatched_vendor_events_never_zero_filled':True,'publisher_only_rows_not_automatically_added':True,'source_vintage_certified':False,'early_historical_universe_certified':False})
    save(HERE/'catalog_summary.json',{'stocks':len(members),'raw_dividend_rows':len(rows),'conditional_cash_rows':sum(r['status']=='PUBLISHER_CASH_CONDITIONAL' for r in rows),'unresolved_cash_rows':sum(r['status']=='UNRESOLVED_FAIL_IF_HELD' for r in rows),'unresolved_price_adjustments':len(adjustments),'returns_computed':False})
    print('EARLY_CATALOG',read(HERE/'catalog_summary.json'),flush=True)

if __name__=='__main__':
    main()
