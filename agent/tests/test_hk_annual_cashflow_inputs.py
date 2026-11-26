import pytest

from backtest.loaders.hk_annual_cashflow_inputs import parse_december_ordinary_shares


def test_legacy_issued_over_authorised():
    text = """For the month ended (dd/mm/yyyy) : 31/12/2019
    I. Movements in Authorised Share Capital Stock code : 1
    Balance at close of the month 8,000,000,000
    II. Movements in Issued Share Capital No. of ordinary shares
    Balance at close of preceding month 3,900,000,000 N/A N/A N/A
    Balance at close of the month 3,856,240,500 N/A N/A N/A
    III. Details of Movements in Issued Share Capital"""
    assert parse_december_ordinary_shares(text,symbol="0001.HK",fiscal_year=2019)=={
        "issued_ordinary_shares":3_856_240_500,"treasury_shares":None,"disclosed_ex_treasury_shares":None,
    }


def test_treasury_reconciliation_and_wrong_identity():
    text = """For the month ended: 31 December 2025
    II. Movements in Issued Shares and/or Treasury Shares
    1. Class of shares Ordinary shares Stock code (if listed) 00700
    Number of issued shares (excluding treasury shares) Number of treasury shares Total number of issued shares
    Balance at close of the month 9,039,143,385 81,092,614 9,120,235,999
    III. Details of Movements in Issued Shares and/or Treasury Shares"""
    assert parse_december_ordinary_shares(text,symbol="0700.HK",fiscal_year=2025)["treasury_shares"]==81_092_614
    with pytest.raises(ValueError,match="unmatched"):
        parse_december_ordinary_shares(text,symbol="0001.HK",fiscal_year=2025)
    with pytest.raises(ValueError,match="reconcile"):
        parse_december_ordinary_shares(text.replace("9,120,235,999","9,120,235,998"),symbol="0700.HK",fiscal_year=2025)
