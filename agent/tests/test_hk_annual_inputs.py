from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.hk_annual_inputs import (
    display_number, hk_annual_snapshot_panel, validate_hk_annual_statement,
)


def source(year=2019, *, news='123', release=None, profit='100', assets='1,000', prior='800'):
    page = (f'Consolidated financial statements RMB million {year} {year-1}\n'
            f'Profit for the year {profit} 80\nTotal assets {assets} {prior}\n')
    evidence = lambda row: [
        dict(page=1, role='row', quote=row),
        dict(page=1, role='column_header', quote=f'{year} {year-1}'),
        dict(page=1, role='unit_header', quote='RMB million'),
        dict(page=1, role='scope_header', quote='Consolidated financial statements'),
    ]
    def field(name, value, row):
        return dict(display_value=value, scope='consolidated', currency='CNY', scale=1000000,
                    start=f'{year}-01-01' if name=='consolidated_profit_after_tax' else None,
                    end=f'{year-1 if name=="previous_total_assets" else year}-12-31', evidence=evidence(row))
    record = dict(symbol='0700.HK', news_id=news, source_sha256='a'*64,
                  document_url='https://www1.hkexnews.hk/listedco/listconews/sehk/2020/0318/example.pdf',
                  release_utc=release or f'{year+1}-03-18T09:00:00Z',
                  period_start=f'{year}-01-01', period_end=f'{year}-12-31',
                  classification='annual_financial', source_review_status='reviewed', fields={})
    for name, value, row in [('consolidated_profit_after_tax',profit,f'Profit for the year {profit} 80'),
                              ('total_assets',assets,f'Total assets {assets} {prior}'),
                              ('previous_total_assets',prior,f'Total assets {assets} {prior}')]:
        record['fields'][name] = field(name,value,row)
    return record, {1:page}


def admit(record=None, pages=None, **source_args):
    if record is None:
        record, pages = source(**source_args)
    return validate_hk_annual_statement(record, page_texts=pages, observed_sha256='a'*64)


def panel(rows, clocks):
    return hk_annual_snapshot_panel(rows, decision_clocks=pd.Series(clocks, index=pd.RangeIndex(len(clocks))))


def test_exact_ratios_and_publication_buffer():
    row=admit()
    assert row['ratios']=={'fund:roa':.1,'fund:asset_growth':.25}
    assert row['available_at']=='2020-03-18T10:00:00+00:00'
    out,audit=panel([row],['2020-03-18T09:59:59Z','2020-03-18T10:00:00Z'])
    assert out.iloc[0].isna().all() and out.iloc[1].tolist()==[.1,.25]
    assert audit[0]['status']=='unknown_no_statement'
    assert not row['historical_vintage_certified']


def test_negative_profit_and_explicit_zero_not_dash():
    assert admit(profit='(100)')['ratios']['fund:roa']==-.1
    assert admit(profit='0')['ratios']['fund:roa']==0
    assert admit(profit='-')['ratios']['fund:roa'] is None


@pytest.mark.parametrize('token',['1e3','NaN','Inf','1,23','--1','USD100','100%','(100','1 000'])
def test_ambiguous_display_rejected(token):
    with pytest.raises(ValueError):display_number(token)


def test_independent_units_scale_before_ratio():
    record,pages=source(profit='100,000')
    record['fields']['consolidated_profit_after_tax']['scale']=1000
    pages[1]+='RMB thousand'
    record['fields']['consolidated_profit_after_tax']['evidence'][2]['quote']='RMB thousand'
    row=admit(record,pages)
    assert row['ratios']['fund:roa']==.1


def test_currency_mismatch_does_not_guess_fx():
    record,pages=source();record['fields']['consolidated_profit_after_tax']['currency']='USD'
    pages[1]+='\nUS$ million\nHK$ million\n'
    record['fields']['consolidated_profit_after_tax']['evidence'][2]['quote']='US$ million'
    row=admit(record,pages)
    assert row['ratios']['fund:roa'] is None and row['ratios']['fund:asset_growth']==.25
    record['fields']['previous_total_assets']['currency']='HKD'
    record['fields']['previous_total_assets']['evidence'][2]['quote']='HK$ million'
    assert admit(record,pages)['ratios']['fund:asset_growth'] is None


@pytest.mark.parametrize('problem',['wrong_year','wrong_scale','wrong_currency'])
def test_review_metadata_must_match_source_header(problem):
    record,pages=source();field=record['fields']['total_assets']
    if problem=='wrong_year':
        pages[1]+='2017 2016'
        field['evidence'][1]['quote']='2017 2016'
    elif problem=='wrong_scale':field['scale']=1000
    else:field['currency']='USD'
    with pytest.raises(ValueError):admit(record,pages)


@pytest.mark.parametrize('change', ['pdf_hash','url','issuer','review','period','future_period','field_period','scope','scale','currency','evidence_role','missing_page','wrong_quote','missing_token','naive_release'])
def test_conflicting_source_contract_rejected(change):
    row,pages=source();field=row['fields']['total_assets']
    if change=='pdf_hash':row['source_sha256']='b'*64
    elif change=='url':row['document_url']='https://example.com/report.pdf'
    elif change=='issuer':row['symbol']='700'
    elif change=='review':row['source_review_status']='unreviewed'
    elif change=='period':row['period_start']='2019-10-01'
    elif change=='future_period':row['release_utc']='2019-05-01T00:00Z'
    elif change=='field_period':field['end']='2018-12-31'
    elif change=='scope':field['scope']='parent'
    elif change=='scale':field['scale']=True
    elif change=='currency':field['currency']='RMB'
    elif change=='evidence_role':field['evidence'].pop()
    elif change=='missing_page':field['evidence'][0]['page']=2
    elif change=='wrong_quote':field['evidence'][0]['quote']='Unseen 1,000 row'
    elif change=='missing_token':field['display_value']='2,000'
    elif change=='naive_release':row['release_utc']='2020-03-18 09:00'
    with pytest.raises(ValueError):admit(row,pages)


def test_latest_missing_field_invalidates_without_fallback():
    old=admit();new,pages=source(year=2020,news='124')
    del new['fields']['consolidated_profit_after_tax']
    out,audit=panel([old,admit(new,pages)],['2020-04-01T00:00Z','2021-04-01T00:00Z'])
    assert out.iloc[0]['fund:roa']==.1 and np.isnan(out.iloc[1]['fund:roa'])
    assert out.iloc[1]['fund:asset_growth']==.25
    assert audit[-1]['selected_news_ids']==['124']


def test_nonfinancial_notice_does_not_supersede_but_unknown_correction_does():
    old=admit();row,pages=source(news='125',release='2020-04-01T00:00Z')
    row.update(classification='nonfinancial',fields={},period_start=None,period_end=None)
    out,_=panel([old,admit(row,pages)],['2020-05-01T00:00Z'])
    assert out.iloc[0]['fund:roa']==.1
    row['classification']='correction_unknown'
    row.update(period_start='2019-01-01',period_end='2019-12-31')
    out,audit=panel([old,admit(row,pages)],['2020-05-01T00:00Z'])
    assert out.iloc[0].isna().all() and audit[0]['status']=='unknown_latest_correction'


def test_administrative_notice_cannot_infer_fiscal_period():
    row,pages=source();row.update(classification='nonfinancial',fields={})
    with pytest.raises(ValueError,match='fiscal period'):admit(row,pages)


def test_stale_statement_measured_from_fiscal_end():
    out,audit=panel([admit()],['2021-07-04T00:00Z'])
    assert out.iloc[0].isna().all() and audit[0]['status']=='unknown_stale_statement'


def test_same_clock_conflict_not_arbitrary_news_id_choice():
    out,audit=panel([admit(),admit(news='124')],['2020-04-01T00:00Z'])
    assert out.iloc[0].isna().all() and audit[0]['status']=='unknown_same_clock_annual_conflict'


def test_later_old_year_correction_cannot_replace_newer_fiscal_statement():
    old=admit(news='125',release='2021-04-20T00:00Z',profit='900')
    current=admit(year=2020,news='126')
    out,audit=panel([old,current],['2021-05-01T00:00Z'])
    assert out.iloc[0]['fund:roa']==.1 and audit[0]['selected_news_ids']==['126']


def test_future_report_values_do_not_change_previous_inputs():
    old=admit();future=admit(year=2020,news='124',profit='900')
    a,_=panel([old],['2020-04-01T00:00Z','2020-12-31T00:00Z'])
    b,_=panel([old,future],['2020-04-01T00:00Z','2020-12-31T00:00Z'])
    pd.testing.assert_frame_equal(a,b)


@pytest.mark.parametrize('problem',['duplicate_news','mixed_issuers','naive_decision','unvalidated','tampered_clock','backwards','duplicate_rows','bad_age'])
def test_invalid_panel_contract_rejected(problem):
    rows=[admit()];clocks=pd.Series(['2020-04-01T00:00Z']);kwargs={}
    if problem=='duplicate_news':rows*=2
    elif problem=='mixed_issuers':rows.append({**rows[0],'symbol':'0005.HK','news_id':'124'})
    elif problem=='naive_decision':clocks.iloc[0]='2020-04-01'
    elif problem=='unvalidated':del rows[0]['input_contract']
    elif problem=='tampered_clock':rows[0]['available_at']='2020-03-18T09:00Z'
    elif problem=='backwards':clocks=pd.Series(['2020-05-01T00:00Z','2020-04-01T00:00Z'])
    elif problem=='duplicate_rows':clocks=pd.Series(['2020-04-01T00:00Z','2020-05-01T00:00Z'],index=[0,0])
    elif problem=='bad_age':kwargs['max_period_end_age_days']=0
    with pytest.raises(ValueError):hk_annual_snapshot_panel(rows,decision_clocks=clocks,**kwargs)


@pytest.mark.parametrize('assets,prior', [('0','800'),('-1','800'),('1,000','0'),('1,000','-5')])
def test_nonpositive_assets_are_unknown(assets,prior):
    row=admit(assets=assets,prior=prior)
    assert row['ratios']['fund:asset_growth'] is None
    if assets in {'0','-1'}:assert row['ratios']['fund:roa'] is None
