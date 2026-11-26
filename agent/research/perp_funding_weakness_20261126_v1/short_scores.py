"""Perpetual funding pressure and price weakness signals."""

import numpy as np


def weakness(panel):
    close = panel["close"]
    move = np.log(close.div(close.shift(1)))
    return move.rsub(move["BTC/USDT:USDT"], axis=0).clip(lower=0)


def funding_pressure(panel):
    rates = panel["observed_funding_day"]
    prior = rates.shift(1).rolling(7).mean()
    return (rates - prior).clip(lower=0).where(rates > 0, 0).where(rates.notna() & prior.notna())
