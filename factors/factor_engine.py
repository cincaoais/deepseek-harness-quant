# -*- coding: utf-8 -*-
"""Price-based factor calculations (raw values, no direction).

factors/market_factors.py exposes FACTOR_FUNCS by name; the direction (sign) of each factor
and which ones are used per market come from config/markets.yaml.
"""
import numpy as np
import pandas as pd


def calc_rps(close: pd.Series, window: int = 120) -> pd.Series:
    """相对强度：过去 window 日涨幅（原始值）"""
    return close / close.shift(window) - 1


def calc_lowvol(close: pd.Series, window: int = 60) -> pd.Series:
    """低波：过去 window 日日收益波动率"""
    return close.pct_change().rolling(window).std()


def calc_new_high(close: pd.Series, window: int = 250) -> pd.Series:
    """52 周新高（0/1）"""
    return (close == close.rolling(window, min_periods=window // 2).max()).astype(float)


def calc_near_high(close: pd.Series, window: int = 250, pct: float = 0.90) -> pd.Series:
    """接近高点：收盘价 / window 日最高点（0-1）"""
    hi = close.rolling(window, min_periods=window // 2).max()
    return (close / hi).clip(upper=1.0)


def calc_momentum(close: pd.Series, window: int = 20) -> pd.Series:
    """动量：过去 window 日涨幅"""
    return close / close.shift(window) - 1


FACTOR_FUNCS = {
    "lowvol_60": lambda c: calc_lowvol(c, 60),
    "near_high_250": lambda c: calc_near_high(c, 250),
    "mom_20": lambda c: calc_momentum(c, 20),
    "mom_120": lambda c: calc_momentum(c, 120),
    "rps_120": lambda c: calc_rps(c, 120),
    "new_high_250": lambda c: calc_new_high(c, 250),
}
