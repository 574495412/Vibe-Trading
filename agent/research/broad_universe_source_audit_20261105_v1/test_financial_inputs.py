from .financial_coverage import fact_index,select,extract


def field(tag,rows):return {tag:{'label':'Net Income (Loss) Attributable to Parent','units':{'USD':rows}}}


def test_no_cross_accession_fill_or_quarter_substitution():
    rows=[{'accn':'a','start':'2022-01-01','end':'2022-12-31','val':100},
          {'accn':'b','start':'2022-01-01','end':'2022-12-31','val':200},
          {'accn':'a','start':'2022-10-01','end':'2022-12-31','val':25}]
    index=fact_index(field('NetIncomeLoss',rows))
    assert select(index,'income','a','2022-12-31')['value']=='100'
    assert select(index,'income','amendment_without_values','2022-12-31')['status']=='UNKNOWN'


def test_revenue_tags_must_agree_instead_of_fallback():
    row={'accn':'a','start':'2022-01-01','end':'2022-12-31','val':100}
    gaap=field('Revenues',[row])|field('RevenueFromContractWithCustomerExcludingAssessedTax',[dict(row,val=101)])
    assert select(fact_index(gaap),'revenue','a','2022-12-31')['reason']=='conflicting'
    gaap['RevenueFromContractWithCustomerExcludingAssessedTax']['units']['USD'][0]['val']=100
    assert select(fact_index(gaap),'revenue','a','2022-12-31')['value']=='100'


def test_instant_assets_and_annual_period_conflict_remain_unknown():
    gaap=field('Assets',[{'accn':'a','start':'2022-01-01','end':'2022-12-31','val':200}])
    assert select(fact_index(gaap),'assets','a','2022-12-31')['status']=='UNKNOWN'
    gaap=field('NetIncomeLoss',[{'accn':'a','start':'2022-01-01','end':'2022-12-31','val':100}])|field('NetCashProvidedByUsedInOperatingActivities',[{'accn':'a','start':'2021-12-30','end':'2022-12-31','val':120}])
    f={'accessionNumber':'a','form':'10-K','reportDate':'2022-12-31','available_at':'2023-02-01T21:00:00+00:00'}
    result=extract(fact_index(gaap),gaap,f)
    assert result['annual_start_conflict'] and result['fields']['previous_cfo']['status']=='UNKNOWN'


def test_previous_year_is_from_current_filing_and_contiguous():
    cfo=[{'accn':'a','start':'2022-02-01','end':'2023-01-31','val':100},
         {'accn':'a','start':'2021-02-01','end':'2022-01-31','val':80},
         {'accn':'old','start':'2021-02-01','end':'2022-01-31','val':999}]
    gaap=field('NetCashProvidedByUsedInOperatingActivities',cfo)
    f={'accessionNumber':'a','form':'10-K','reportDate':'2023-01-31','available_at':'2023-03-01T21:00:00+00:00'}
    result=extract(fact_index(gaap),gaap,f)
    assert result['fields']['previous_cfo']['value']=='80'
    assert result['fields']['two_year_prior_cfo']['status']=='UNKNOWN'
