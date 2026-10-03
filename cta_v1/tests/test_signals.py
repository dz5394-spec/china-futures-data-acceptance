"""signals.py 单测：F5 开仓组合 / Q8 / Q9。"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cta_v1.signals import _barriers, generate_signals

CFG = json.loads((Path(__file__).resolve().parents[1] / "config" / "strategy_v1.json").read_text(encoding="utf-8"))
# 测试用 RB 合约参数覆盖（与 strategy_v1.json 一致，此处仅收窄品种）
CFG["contracts"] = {"RB": CFG["contracts"]["RB"]}


def _flat(n, price=100.0, oi=200000):
    return pd.DataFrame({
        "datetime": pd.date_range("2024-01-01", periods=n, freq="30min"),
        "open": [price] * n, "high": [price + 0.5] * n, "low": [price - 0.5] * n,
        "close": [price] * n, "volume": [100] * n,
        "open_oi": [oi] * n, "close_oi": [oi] * n,
    })


def _regime_low(dates):
    return pd.Series("low", index=pd.to_datetime(dates).dt.date)


def test_mv_signal_fires_in_low_regime():
    df = _flat(80)
    # bar74 阴，bar75 阳 → 反转；bar75 持仓量 1300 → 回升
    df.loc[74, "close"] = 99.8
    df.loc[75, "open"] = 99.8
    df.loc[75, "close"] = 100.5
    df.loc[75, "close_oi"] = 260000
    out = generate_signals(df, _regime_low(df["datetime"]), "RB", CFG)
    assert out["signal"].iloc[75] == 1
    assert out["reason"].iloc[75] == "均线粘合+量价"


def test_direction_mismatch_blocked():
    df = _flat(80)
    df.loc[74, "close"] = 99.8
    df.loc[75, "open"] = 99.8
    df.loc[75, "close"] = 100.5
    df.loc[75, "close_oi"] = 260000
    regime = pd.Series("high", index=pd.to_datetime(df["datetime"]).dt.date)
    out = generate_signals(df, regime, "RB", CFG)
    assert out["signal"].iloc[75] == 0
    assert out["reason"].iloc[75] == "方向不一致"


def test_q8_stop_too_big_blocked():
    df = _flat(80)
    for i in range(56, 76):  # 20 根内最低点拉到 90 → 所需止损巨大
        df.loc[i, "low"] = 90.0
    df.loc[74, "close"] = 99.8
    df.loc[75, "open"] = 99.8
    df.loc[75, "close"] = 100.5
    df.loc[75, "close_oi"] = 260000
    out = generate_signals(df, _regime_low(df["datetime"]), "RB", CFG)
    assert out["signal"].iloc[75] == 0
    assert out["reason"].iloc[75] == "止损太大"


def test_q9_integer_barrier():
    from cta_v1.signals import add_features
    df = add_features(_flat(80, price=199.0), CFG)
    entry, tp = 199.0, 203.0
    assert _barriers(entry, tp, df, 79, CFG, 1) == "整数关口"  # 200 在中间
    assert _barriers(entry, 199.5, df, 79, CFG, 1) is None
