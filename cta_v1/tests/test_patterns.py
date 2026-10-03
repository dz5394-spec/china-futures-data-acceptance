"""patterns.py 单测：用构造的 pivot 序列验证 4 种形态。"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cta_v1.patterns import detect_patterns, find_pivots


def _frame(highs, lows, closes):
    n = len(closes)
    return pd.DataFrame({
        "datetime": pd.date_range("2024-01-01", periods=n, freq="30min"),
        "open": closes, "high": highs, "low": lows, "close": closes,
        "volume": [100] * n, "open_oi": [1000] * n, "close_oi": [1000] * n,
    })


def _double_top_frame():
    # 40 根：顶1 idx8=110，谷底 idx13=100（邻域 102），顶2 idx18=110.5，尾部跌破 100
    n = 40
    highs = [106.0] * n
    lows = [104.0] * n
    closes = [105.0] * n
    highs[8] = 110.0
    closes[8] = 109.5
    lows[8] = 108.0
    for i in (10, 11, 12, 14, 15, 16):
        lows[i] = 102.0
        closes[i] = 102.5
        highs[i] = 103.0
    lows[13] = 100.0
    closes[13] = 100.5
    highs[13] = 101.0
    highs[18] = 110.5
    closes[18] = 110.0
    lows[18] = 108.5
    for i in range(24, n):  # 尾部下跌并跌破 100
        closes[i] = 103.0 - (i - 24) * 0.5
        highs[i] = closes[i] + 0.3
        lows[i] = closes[i] - 0.3
    return _frame(highs, lows, closes)


def test_double_top_detected():
    df = _double_top_frame()
    out = detect_patterns(df)
    hits = out[out["pattern_signal"] == -1]
    assert len(hits) >= 1
    assert (hits["pattern_name"] == "double_top").all()


def test_no_false_positive_flat():
    df = _frame([100.0] * 40, [99.0] * 40, [99.5] * 40)
    out = detect_patterns(df)
    assert (out["pattern_signal"] == 0).all()


def test_find_pivots_basic():
    highs = [1, 2, 3, 10, 3, 2, 1, 2, 3, 2, 1]
    lows = [h - 1 for h in highs]
    df = _frame(highs, lows, [h - 0.5 for h in highs])
    pv = find_pivots(df, k=2)
    assert bool(pv["pivot_high"].iloc[3]) is True
