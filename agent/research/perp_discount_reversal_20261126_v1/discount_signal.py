"""Scores for the frozen price/mark dislocation experiment."""

import numpy as np


def selloff(panel):
    move = np.log(panel["close"] / panel["open"])
    scale = move.shift(1).rolling(42).std().where(lambda value: value > 0)
    return (-move / scale).clip(lower=0)


def discount(panel):
    basis = np.log(panel["mark_close"] / panel["traded_close"])
    typical = basis.abs().shift(1).rolling(42).median().clip(lower=0.0001)
    return basis.clip(lower=0) / typical
