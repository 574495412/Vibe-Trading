"""Review fitted-month diagnostics and the actual-held terminal failure only."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json
import pandas as pd
from src.tools.factor_analysis_tool import FactorAnalysisTool
from backtest.engines.known_cash_merger import validate_known_cash_merger
from common import HERE,STUDIES,read,save,sha


def main():
    protocol=read(HERE/'protocol.json')
    book=STUDIES/'us_pre2021_terminal_events_20261111_v1/event_book.json'
    twtr=next(x for x in read(book)['events'] if x['symbol']=='TWTR')
    assert sha(twtr['source_file'])==twtr['source_sha256'] and sha(twtr['source_text'])==twtr['source_text_sha256']
    text=Path(twtr['source_text']).read_text()
    assert '$54.20' in text and 'October 27, 2022' in text
    event=dict(kind='merger',symbol='TWTR.US',date=twtr['processing_date'],legal_date=twtr['legal_date'],last_trade_date=twtr['last_observed_quote'],
        amount=float(twtr['cash']),cash_currency='USD',pay_date=None,payment_status='unconfirmed',us_known_cash_merger_contract=True,
        completion_confirmed=True,source=twtr['source'],completion_source=twtr['source'],cash_amount_source=twtr['source'],
        cash_entitlement_id='TWTR_20221027_KNOWN_CASH',availability_source='Frozen SEC acceptance clock for0001193125-22-272772',
        availability_model='SEC acceptance plus1h, unchanged native contract',completion_available_at=twtr['SEC_available_at_plus1h'])
    try:validate_known_cash_merger(event,us_cash_account=True)
    except ValueError as exc:rejection=str(exc)
    else:raise AssertionError('Late clock must not create a pre-open entitlement')
    assert 'earlier session-open' in rejection
    opening=datetime(2022,10,28,9,30,tzinfo=ZoneInfo('America/New_York'))
    assert datetime.fromisoformat(event['completion_available_at'])>opening
    save(HERE/'held_event_review.json',dict(symbol='TWTR.US',actual_failed_account_keys=[x['key'] for x in read(HERE/'runtime/accounts_early_v1/accounts.json') if x['status']!='ok'],
        cash_per_share_known=54.2,completion_fact_known=True,processing_open=opening.isoformat(),SEC_available_at=event['completion_available_at'],
        native_known_cash_preflight='rejected',native_rejection=rejection,account_return_evidence='UNKNOWN',
        no_synthetic_sale=True,no_zero_loss_or_guessed_payment=True,no_hypothesis_or_signal_change=True,
        source_event_book=str(book),source_event_book_sha256=sha(book),primary_source=twtr['source_file'],primary_sha256=twtr['source_sha256'],
        further_backfill_stopped_reason='Completed later-period standard and stress cases already fail the frozen CAGR improvement gate; predictive gates also fail. More corporate-action engineering cannot rescue this frozen family.',new_market_data_requests=0))
    records=read(HERE/'runtime/model/training_records.json')
    fitted=[x for x in records if x['mode']=='ridge'];weights=pd.DataFrame([x['coefficients'] for x in fitted],index=[x['decision'] for x in fitted])
    normalized=weights.div(weights.abs().sum(axis=1),axis=0)
    normalized.to_csv(HERE/'runtime/model/normalized_weights_review.csv')
    save(HERE/'model_weight_review.json',dict(fitted_months=len(fitted),fallback_months=len(records)-len(fitted),
        first_fitted_decision=fitted[0]['decision'],last_fitted_decision=fitted[-1]['decision'],
        negative_weight_months={c:int(weights[c].lt(0).sum()) for c in weights},
        median_abs_normalized_weight={c:float(normalized[c].abs().median()) for c in normalized},
        last_coefficients=fitted[-1]['coefficients'],qualification='A missing indicator is a disclosed model design feature, not independently established economic alpha; signed coefficients were learned solely from past completed labels.'))
    # The inherited calendar split omits a boundary month; show all12 fitted
    # early months explicitly, without replacing the original all-period gate.
    out=HERE/'runtime/inputs_early';days=pd.DatetimeIndex([x['decision'] for x in fitted if x['decision']<='2022-11-30'])
    assert len(days)==12
    labels=pd.read_csv(out/'diagnostics/all/returns.csv',index_col=0,parse_dates=True).reindex(days)
    dest=out/'supporting_fitted_months';dest.mkdir(exist_ok=False);labels.to_csv(dest/'returns.csv')
    receipts=[]
    for policy in ['full','learned']:
        frame=pd.read_csv(out/(policy+'.csv'),index_col=0,parse_dates=True).reindex(days).where(labels.notna())
        frame.to_csv(dest/(policy+'.csv'))
        result=json.loads(FactorAnalysisTool().execute(factor_csv=str(dest/(policy+'.csv')),return_csv=str(dest/'returns.csv'),output_dir=str(dest/'artifacts'/policy),n_groups=5))
        assert result['status']=='ok',result
        receipts.append(dict(cohort='early',split='supporting_fitted_months',factor=policy,result=result,factor_csv=str(dest/(policy+'.csv')),return_csv=str(dest/'returns.csv')))
    save(HERE/'supporting_model_factor_receipts.json',receipts)
    print('REVIEWED TWTR late clock rejection;2 failed returns remain UNKNOWN;57 causal fits;2 additional fitted-month native diagnostics')


if __name__=='__main__':main()
