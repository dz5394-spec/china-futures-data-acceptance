"""F5.1 形态识别（V1：4 种 pivot 形态）。

架构师细化（冻结文档未规定数值的部分，V1 实现选择，V1.1 可优化）：
- pivot：窗口 k=3，high[i] 为前后各 3 根内最高 → 局部高点（低点同理）
- 双顶/底：两个同向 pivot 高度差 < 2%，间隔 ≥ 5 根，中间有反向 pivot；
  颈线 = 中间反向 pivot 的极值；收盘价穿越颈线 → 信号（cross 判定，不重复）
- 头肩顶/底：5 个交替 pivot，中间为最高/最低；
  颈线 = 两处次级低/高点中更保守的一端（顶：min；底：max），收盘价突破 → 信号
- 形态回看窗口：60 根 30 分钟 K 线
- 突破确认：30 分钟收盘价（冻结 F5.1）

输出 detect_patterns(df) -> DataFrame["pattern_signal", "pattern_name"]，
pattern_signal: +1 做多 / -1 做空 / 0 无。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

PIVOT_K = 3
DOUBLE_TOL = 0.02
MIN_SEP = 5
LOOKBACK = 60


def find_pivots(df: pd.DataFrame, k: int = PIVOT_K) -> pd.DataFrame:
    """返回每根 bar 是否为局部高/低点。"""
    high, low = df["high"].to_numpy(), df["low"].to_numpy()
    n = len(df)
    ph = np.zeros(n, dtype=bool)
    pl = np.zeros(n, dtype=bool)
    for i in range(k, n - k):
        win_h = high[i - k:i + k + 1]
        if high[i] == win_h.max() and (high[i] > high[i - k:i]).all() \
                and (high[i] > high[i + 1:i + k + 1]).all():
            ph[i] = True
        win_l = low[i - k:i + k + 1]
        if low[i] == win_l.min() and (low[i] < low[i - k:i]).all() \
                and (low[i] < low[i + 1:i + k + 1]).all():
            pl[i] = True
    return pd.DataFrame({"pivot_high": ph, "pivot_low": pl}, index=df.index)


def _recent(pivots: pd.DataFrame, i: int, kind: str) -> list[int]:
    start = max(0, i - LOOKBACK)
    col = "pivot_high" if kind == "high" else "pivot_low"
    return [int(j) for j in pivots.index[start:i] if pivots.loc[j, col]]


def detect_double_top(df: pd.DataFrame) -> pd.Series:
    """双顶：收盘跌破两高点之间的谷底 → -1。"""
    pivots, high, low, close = find_pivots(df), df["high"], df["low"], df["close"]
    sig = pd.Series(0, index=df.index)
    for i in range(1, len(df)):
        highs = _recent(pivots, i, "high")
        if len(highs) < 2:
            continue
        a, c = highs[-2], highs[-1]
        if c - a < MIN_SEP or abs(high[a] - high[c]) / high[a] > DOUBLE_TOL:
            continue
        between = [j for j in _recent(pivots, i, "low") if a < j < c]
        if not between:
            continue
        neck = low[between[-1]]
        if close.iloc[i] < neck <= close.iloc[i - 1]:
            sig.iloc[i] = -1
    return sig.rename("double_top")


def detect_double_bottom(df: pd.DataFrame) -> pd.Series:
    """双底：收盘突破两低点之间的峰顶 → +1。"""
    pivots, high, low, close = find_pivots(df), df["high"], df["low"], df["close"]
    sig = pd.Series(0, index=df.index)
    for i in range(1, len(df)):
        lows = _recent(pivots, i, "low")
        if len(lows) < 2:
            continue
        a, c = lows[-2], lows[-1]
        if c - a < MIN_SEP or abs(low[a] - low[c]) / low[a] > DOUBLE_TOL:
            continue
        between = [j for j in _recent(pivots, i, "high") if a < j < c]
        if not between:
            continue
        neck = high[between[-1]]
        if close.iloc[i] > neck >= close.iloc[i - 1]:
            sig.iloc[i] = 1
    return sig.rename("double_bottom")


def _alternating_five(pivots: pd.DataFrame, i: int) -> list[tuple[int, str]] | None:
    """取 i 之前最近的 5 个交替 pivot（高低交替），不足返回 None。"""
    start = max(0, i - LOOKBACK)
    seq: list[tuple[int, str]] = []
    for j in pivots.index[start:i]:
        if pivots.loc[j, "pivot_high"]:
            kind = "H"
        elif pivots.loc[j, "pivot_low"]:
            kind = "L"
        else:
            continue
        if seq and seq[-1][1] == kind:
            seq[-1] = (j, kind)  # 同向相邻取更极端的后者，简化
        else:
            seq.append((j, kind))
    return seq[-5:] if len(seq) >= 5 else None


def detect_head_shoulders_top(df: pd.DataFrame) -> pd.Series:
    """头肩顶：H-L-H-L-H，中间最高；收盘跌破颈线(min 两低点) → -1。"""
    pivots, high, low, close = find_pivots(df), df["high"], df["low"], df["close"]
    sig = pd.Series(0, index=df.index)
    for i in range(1, len(df)):
        seq = _alternating_five(pivots, i)
        if not seq or [k for _, k in seq] != ["H", "L", "H", "L", "H"]:
            continue
        (h1, _), (l1, _), (h2, _), (l2, _), (h3, _) = seq
        if not (high[h2] > high[h1] and high[h2] > high[h3]):
            continue
        if h3 - h1 < MIN_SEP * 2:
            continue
        neck = min(low[l1], low[l2])
        if close.iloc[i] < neck <= close.iloc[i - 1]:
            sig.iloc[i] = -1
    return sig.rename("hs_top")


def detect_head_shoulders_bottom(df: pd.DataFrame) -> pd.Series:
    """头肩底：镜像；收盘突破颈线(max 两高点) → +1。"""
    pivots, high, low, close = find_pivots(df), df["high"], df["low"], df["close"]
    sig = pd.Series(0, index=df.index)
    for i in range(1, len(df)):
        seq = _alternating_five(pivots, i)
        if not seq or [k for _, k in seq] != ["L", "H", "L", "H", "L"]:
            continue
        (l1, _), (h1, _), (l2, _), (h2, _), (l3, _) = seq
        if not (low[l2] < low[l1] and low[l2] < low[l3]):
            continue
        if l3 - l1 < MIN_SEP * 2:
            continue
        neck = max(high[h1], high[h2])
        if close.iloc[i] > neck >= close.iloc[i - 1]:
            sig.iloc[i] = 1
    return sig.rename("hs_bottom")


def detect_patterns(df: pd.DataFrame) -> pd.DataFrame:
    """合并 4 种形态：pattern_signal(+1/-1/0)，pattern_name。"""
    parts = {
        "double_top": detect_double_top(df),
        "double_bottom": detect_double_bottom(df),
        "hs_top": detect_head_shoulders_top(df),
        "hs_bottom": detect_head_shoulders_bottom(df),
    }
    sig = pd.Series(0, index=df.index, name="pattern_signal")
    name = pd.Series("", index=df.index, name="pattern_name")
    for pname, s in parts.items():
        hit = s != 0
        sig = sig.where(~hit, s)
        name = name.where(~hit, pname)
    return pd.DataFrame({"pattern_signal": sig, "pattern_name": name})
