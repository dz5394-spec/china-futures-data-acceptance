"""indicators.py / regime.py 单测（合成数据）。"""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cta_v1.indicators import add_atr, add_ma, intraday_surge, ma_bind, oi_surge, reversal_bars
from cta_v1.regime import compute_regime


def _bars(n, close_start=100.0, step=0.0):
    closes = [close_start + i * step for i in range(n)]
    return pd.DataFrame({
        "datetime": pd.date_range("2024-01-01", periods=n, freq="30min"),
        "open": [c - 0.2 for c in closes],
        "high": [c + 0.5 for c in closes],
        "low": [c - 0.5 for c in closes],
        "close": closes,
        "volume": [100] * n,
        "open_oi": [1000] * n,
        "close_oi": [1000] * n,
    })


def test_add_ma():
    df = add_ma(_bars(10), [3])
    assert df["ma3"].iloc[:2].isna().all()
    assert df["ma3"].iloc[2] == pytest.approx((100 + 100 + 100) / 3)


def test_add_atr_wilder():
    # 手算：TR=[1.0,1.5,1.5]，Wilder(2): [NaN,1.25,1.375]
    df = pd.DataFrame({
        "high": [10.5, 11.5, 12.5], "low": [9.5, 10.5, 11.5],
        "close": [10.0, 11.0, 12.0], "open": [10, 11, 12],
        "datetime": pd.date_range("2024-01-01", periods=3, freq="30min"),
        "volume": [1, 1, 1], "open_oi": [1, 1, 1], "close_oi": [1, 1, 1],
    })
    out = add_atr(df, period=2)
    assert out["atr"].iloc[0] != out["atr"].iloc[0]  # NaN
    assert out["atr"].iloc[1] == pytest.approx(1.25)
    assert out["atr"].iloc[2] == pytest.approx(1.375)


def test_oi_surge():
    df = _bars(15)
    df.loc[14, "close_oi"] = 1300  # > 1000*1.2
    s = oi_surge(df["close_oi"], lookback=10, multiple=1.2)
    assert bool(s.iloc[14]) is True
    assert not s.iloc[:14].any()


def test_ma_bind_flat():
    df = add_ma(_bars(12), [5, 10, 20])
    # 前 20 根 ma20 为 NaN → bind 全 False；构造后段全平
    s = ma_bind(df, [5, 10], threshold=0.003, min_bars=3)
    assert bool(s.iloc[-1]) is True  # 完全粘合
    df2 = df.copy()
    df2.loc[11, "close"] = 200.0  # 拉开
    df2 = add_ma(df2, [5, 10])
    s2 = ma_bind(df2, [5, 10], threshold=0.003, min_bars=3)
    assert bool(s2.iloc[-1]) is False


def test_reversal_bars():
    df = _bars(5)
    df.loc[3, "close"] = df.loc[3, "open"] + 1.0  # 阳
    df.loc[4, "close"] = df.loc[4, "open"] - 1.0  # 阴
    s = reversal_bars(df)
    assert bool(s.iloc[4]) is True
    assert not s.iloc[:4].any()


def test_intraday_surge():
    df = _bars(10, step=0.0)
    # 连续 3 根大阳线
    for i in (7, 8, 9):
        df.loc[i, "open"] = 100.0
        df.loc[i, "close"] = 103.0
        df.loc[i, "high"] = 103.5
        df.loc[i, "low"] = 99.5
    df = add_atr(df, period=14)
    df.loc[:, "atr"] = 1.0  # ATR=1，累计涨幅 3 > 1
    s = intraday_surge(df, bars=3, atr_multiple=1.0)
    assert bool(s.iloc[9]) is True
    assert not s.iloc[:7].any()  # bar6: 3 根累计涨幅仅 0.2 < ATR


def _daily(n, lo_start, hi_start, step):
    rows = []
    for i in range(n):
        lo, hi = lo_start + i * step, hi_start + i * step
        rows.append({"datetime": pd.Timestamp("2023-01-01") + pd.Timedelta(days=i),
                     "high": hi, "low": lo, "close": (hi + lo) / 2})
    return pd.DataFrame(rows)


def test_regime_low():
    d = _daily(126, 98.5, 100.0, -0.24)  # 跌势：100→69.8
    s = compute_regime(d)
    assert s.iloc[-1] == "low"


def test_regime_high():
    d = _daily(126, 70.0, 71.5, 0.24)  # 涨势：70→100.2
    s = compute_regime(d)
    assert s.iloc[-1] == "high"


def test_regime_mid_flat():
    d = _daily(126, 99.0, 100.0, 0.0)
    s = compute_regime(d)
    assert s.iloc[-1] == "mid"


def test_regime_insufficient_data():
    d = _daily(50, 90.0, 100.0, 0.0)
    s = compute_regime(d)
    assert (s == "mid").all()
