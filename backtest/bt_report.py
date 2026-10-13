# -*- coding: utf-8 -*-
"""Performance metrics for a daily return series (used by backtest/market_validation.py and
market_timing.py): annual return, Sharpe, max drawdown and friends via compute_metrics()."""
import numpy as np
import pandas as pd


def _annual_factor(index):
    """按 index 频率推断年化因子：日线 252，周 52，月 12，否则 252"""
    if len(index) < 2:
        return 252
    dt = pd.Series(index)
    if not pd.api.types.is_datetime64_any_dtype(dt):
        dt = pd.to_datetime(dt)
    delta_days = (dt.iloc[-1] - dt.iloc[0]).days
    if delta_days <= 0:
        return 252
    per_year = len(dt) / (delta_days / 365.25)
    return max(per_year, 1.0)


def compute_metrics(returns: pd.Series) -> dict:
    """标准回测指标（日/月收益序列通用）"""
    r = pd.Series(returns).astype(float).dropna()
    if len(r) == 0:
        return {}
    af = _annual_factor(r.index)
    eq = (1 + r).cumprod()
    total = float(eq.iloc[-1] - 1)
    annual = float((1 + total) ** (af / max(len(r), 1)) - 1)
    dd = (eq / eq.cummax() - 1)
    max_dd = float(dd.min())
    vol = float(r.std() * np.sqrt(af))
    sharpe = float(r.mean() / r.std() * np.sqrt(af)) if r.std() > 0 else 0.0
    downside = r[r < 0].std()
    sortino = float(r.mean() / downside * np.sqrt(af)) if downside and downside > 0 else 0.0
    calmar = float(annual / abs(max_dd)) if max_dd < 0 else 0.0
    win_rate = float((r > 0).mean())
    # 月收益聚合（用于月胜率/月度热图）
    try:
        mr = r.resample("ME").apply(lambda x: (1 + x).prod() - 1) if af > 100 else r
    except Exception:
        mr = r
    return {
        "total_return": total, "annual_return": annual, "max_drawdown": max_dd,
        "volatility": vol, "sharpe": sharpe, "sortino": sortino, "calmar": calmar,
        "win_rate": win_rate, "n_days": int(len(r)),
        "best_day": float(r.max()), "worst_day": float(r.min()),
        "final_nav": float(eq.iloc[-1]),
        "monthly_win_rate": float((mr > 0).mean()) if len(mr) else 0.0,
    }
