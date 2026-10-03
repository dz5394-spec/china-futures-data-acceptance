"""指标层：MA / ATR / 持仓量特征。

全部为纯函数，输入带 datetime/open/high/low/close/volume/open_oi/close_oi 列的
DataFrame（按 datetime 升序），返回新增列。无未来函数：所有滚动窗口只用
当前及之前的数据。
"""
from __future__ import annotations

import pandas as pd


def add_ma(frame: pd.DataFrame, periods: list[int]) -> pd.DataFrame:
    """收盘价简单移动平均，列名 ma5/ma10/…"""
    out = frame.copy()
    for p in periods:
        out[f"ma{p}"] = out["close"].rolling(p, min_periods=p).mean()
    return out


def add_atr(frame: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """Wilder 平滑 ATR。TR 取 max(high-low, |high-prev_close|, |low-prev_close|)。"""
    out = frame.copy()
    high, low, close = out["high"], out["low"], out["close"]
    prev_close = close.shift(1)
    tr = pd.concat([high - low,
                    (high - prev_close).abs(),
                    (low - prev_close).abs()], axis=1).max(axis=1)
    out["atr"] = tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    return out


def oi_surge(close_oi: pd.Series, lookback: int = 10, multiple: float = 1.2) -> pd.Series:
    """Q3A 持仓量明显回升：当前 > 之前 lookback 根已收盘 K 线均值 × multiple。

    不含当前根（shift(1)），无未来函数。
    """
    baseline = close_oi.shift(1).rolling(lookback, min_periods=lookback).mean()
    return (close_oi > baseline * multiple).fillna(False)


def _consecutive_true(mask: pd.Series, n: int) -> pd.Series:
    """mask 连续 n 根为 True（含当前根）的位置。"""
    return (mask.rolling(n, min_periods=n)
                .apply(lambda w: bool(w.all()), raw=True)
                .fillna(False).astype(bool))


def ma_bind(frame: pd.DataFrame, periods: list[int], threshold: float,
            min_bars: int = 3) -> pd.Series:
    """Q1A 均线粘合：(max-min)/当前收盘价 < threshold，且持续 min_bars 根。

    periods 内的 ma 列必须已由 add_ma 生成。
    """
    mas = pd.concat([frame[f"ma{p}"] for p in periods], axis=1)
    rel = (mas.max(axis=1) - mas.min(axis=1)) / frame["close"]
    bound = (rel < threshold).fillna(False)
    return _consecutive_true(bound, min_bars).rename("ma_bind")


def reversal_bars(frame: pd.DataFrame, bars: int = 2) -> pd.Series:
    """Q4C 分时反转：最近 bars 根 K 线涨跌方向相反（以 close-open 符号计）。

    bars=2 时即最近一根与前一根方向相反。
    """
    direction = (frame["close"] - frame["open"]).map(lambda x: 1 if x > 0 else (-1 if x < 0 else 0))
    if bars != 2:
        raise NotImplementedError("V1 仅实现 bars=2（Q4C 冻结值）")
    prev = direction.shift(1).fillna(0)
    flipped = (direction != 0) & (prev != 0) & (direction != prev)
    return flipped.rename("reversal")


def intraday_surge(frame: pd.DataFrame, bars: int = 3, atr_multiple: float = 1.0) -> pd.Series:
    """Q2B 急涨急跌过滤：连续 bars 根同向、且累计涨跌幅 > atr_multiple × ATR(14)。

    返回 True 的位置表示"当日不追该方向"（信号需被过滤掉）。
    """
    direction = (frame["close"] - frame["open"]).map(lambda x: 1 if x > 0 else (-1 if x < 0 else 0))
    same_dir = (direction == direction.shift(1)) & (direction != 0)
    same_3 = _consecutive_true(same_dir, bars - 1)
    move = (frame["close"] - frame["open"].shift(bars - 1)).abs()
    return (same_3 & (move > atr_multiple * frame["atr"])).fillna(False).rename("surge")
