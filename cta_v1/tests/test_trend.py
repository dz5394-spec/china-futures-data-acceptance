"""F4.5 趋势判定 / 行为 C / F1.8 回撤熔断单测。"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cta_v1.backtest import DrawdownControl
from cta_v1.regime import compute_trend, kaufman_er
from cta_v1.signals import generate_signals

CFG = json.loads((Path(__file__).resolve().parents[1] / "config" / "strategy_v1.json").read_text(encoding="utf-8"))
CFG["contracts"] = {"RB": CFG["contracts"]["RB"]}


def test_kaufman_er_straight_line():
    # 直线上涨：净涨跌 == 总波动 → ER = 1
    close = pd.Series([100.0 + i for i in range(40)])
    er = kaufman_er(close, 30)
    assert er.iloc[39] == 1.0


def test_kaufman_er_choppy():
    # 来回震荡：净涨跌 ~0 → ER ~0
    close = pd.Series([100.0 + (i % 2) for i in range(40)])
    er = kaufman_er(close, 30)
    assert er.iloc[39] < 0.1


def _daily_trend(n=120, drift=1.0):
    rows = []
    for i in range(n):
        c = 100.0 + i * drift
        rows.append({"datetime": pd.Timestamp("2023-01-01") + pd.Timedelta(days=i),
                     "high": c + 0.5, "low": c - 0.5, "close": c})
    return pd.DataFrame(rows)


def test_compute_trend_up():
    d = _daily_trend(drift=1.0)  # 稳定上涨
    t = compute_trend(d, CFG)
    assert t.iloc[-1] == "up"


def test_compute_trend_down():
    d = _daily_trend(drift=-1.0)
    t = compute_trend(d, CFG)
    assert t.iloc[-1] == "down"


def test_compute_trend_range():
    d = _daily_trend(drift=0.0)
    # 加噪声避免 ER 退化
    import numpy as np
    rng = np.random.default_rng(0)
    d["close"] = d["close"] + rng.normal(0, 0.3, len(d))
    d["high"] = d["close"] + 0.5
    d["low"] = d["close"] - 0.5
    t = compute_trend(d, CFG)
    assert t.iloc[-1] == "range"


def _cfg_with_method(method):
    import copy
    c = copy.deepcopy(CFG)
    c["trend"]["method"] = method
    return c


def test_compute_trend_adx_up():
    from cta_v1.regime import add_adx
    d = _daily_trend(n=200, drift=1.0)
    f = add_adx(d, 14)
    assert f["adx"].iloc[-1] > 25  # 稳定上涨 ADX 应显著
    t = compute_trend(d, _cfg_with_method("adx"))
    assert t.iloc[-1] == "up"


def test_compute_trend_ma_up():
    d = _daily_trend(n=200, drift=1.0)
    t = compute_trend(d, _cfg_with_method("ma"))
    assert t.iloc[-1] == "up"


def test_compute_trend_ma_range():
    import numpy as np
    rng = np.random.default_rng(1)
    d = _daily_trend(n=200, drift=0.0)
    d["close"] = d["close"] + rng.normal(0, 0.5, len(d))
    d["high"] = d["close"] + 0.5
    d["low"] = d["close"] - 0.5
    t = compute_trend(d, _cfg_with_method("ma"))
    assert t.iloc[-1] == "range"


def test_compute_trend_none():
    d = _daily_trend(n=120, drift=1.0)
    t = compute_trend(d, _cfg_with_method("none"))
    assert (t == "range").all()


def _flat_bars(n, price=100.0):
    return pd.DataFrame({
        "datetime": pd.date_range("2024-01-01", periods=n, freq="30min"),
        "open": [price] * n, "high": [price + 0.5] * n, "low": [price - 0.5] * n,
        "close": [price] * n, "volume": [100] * n,
        "open_oi": [200000] * n, "close_oi": [200000] * n,
    })


def _mk_trend_state(state, dates):
    return pd.Series(state, index=pd.to_datetime(dates).dt.date)


def test_strict_behavior_needs_pattern_and_mv():
    # 趋势市 + 行为 C：只有均量价（无形态）→ 不开仓
    df = _flat_bars(80)
    df.loc[74, "close"] = 99.8
    df.loc[75, "open"] = 99.8
    df.loc[75, "close"] = 100.5
    df.loc[75, "close_oi"] = 260000
    regime = _mk_trend_state("low", df["datetime"])
    trend = _mk_trend_state("up", df["datetime"])
    out = generate_signals(df, regime, "RB", CFG, trend=trend)
    assert out["signal"].iloc[75] == 0
    assert out["reason"].iloc[75] == "趋势市条件不足"


def test_halt_behavior_no_signals_in_trend():
    df = _flat_bars(80)
    df.loc[74, "close"] = 99.8
    df.loc[75, "open"] = 99.8
    df.loc[75, "close"] = 100.5
    df.loc[75, "close_oi"] = 260000
    cfg2 = json.loads(json.dumps(CFG))
    cfg2["trend"]["behavior"] = "halt"
    regime = _mk_trend_state("low", df["datetime"])
    trend = _mk_trend_state("up", df["datetime"])
    out = generate_signals(df, regime, "RB", cfg2, trend=trend)
    assert (out["signal"] == 0).all()


def test_drawdown_halt():
    ddc = DrawdownControl(0.30)
    ddc.peak = 100.0
    assert ddc.update(95.0, pd.Timestamp("2024-01-01")) is False
    assert ddc.update(69.0, pd.Timestamp("2024-01-02")) is True  # 回撤 31%
    assert ddc.halted is True
    ddc.annual_reset(100.0)  # F1.1 年度结算后恢复
    assert ddc.halted is False
    assert ddc.update(95.0, pd.Timestamp("2025-01-02")) is False
