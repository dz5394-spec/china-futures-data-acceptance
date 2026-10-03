"""F4 多空逻辑：126 交易日高低位判定。

输入：日线 DataFrame（datetime 列为日期，high/low/close 列），按日期升序。
输出：Series（index=日期），取值为 "high"（只做空）/ "low"（只做多）/ "mid"（看形态）。

规则（STRATEGY_FREEZE_V1.md F4.2/F4.3）：
- 低位：过去 126 交易日 (最高-最低)/最高 > 20%，且 (现价-126日最低) < 126日跌幅/3
- 高位：过去 126 交易日 (最高-最低)/最低 > 20%，且 (126日最高-现价) < 126日涨幅/3
- 现价 = 当日日线收盘价；窗口含当日（调用方需 shift(1) 避免未来函数）
- 数据不足 126 天 → "mid"；两者同时成立（震荡市）→ "mid"
"""
from __future__ import annotations

import pandas as pd


def compute_regime(daily: pd.DataFrame, lookback: int = 126,
                   trend_threshold: float = 0.20,
                   proximity_fraction: float = 1 / 3) -> pd.Series:
    frame = daily.copy().reset_index(drop=True)
    states: list[str] = []
    for i in range(len(frame)):
        if i + 1 < lookback:
            states.append("mid")
            continue
        win = frame.iloc[i + 1 - lookback:i + 1]
        hi = float(win["high"].max())
        lo = float(win["low"].min())
        px = float(frame["close"].iloc[i])
        rng = hi - lo
        if rng <= 0:
            states.append("mid")
            continue
        down_pct = (hi - lo) / hi if hi > 0 else 0.0
        up_pct = (hi - lo) / lo if lo > 0 else 0.0
        is_low = down_pct > trend_threshold and (px - lo) < rng * proximity_fraction
        is_high = up_pct > trend_threshold and (hi - px) < rng * proximity_fraction
        if is_low and not is_high:
            states.append("low")
        elif is_high and not is_low:
            states.append("high")
        else:
            states.append("mid")
    return pd.Series(states, index=pd.to_datetime(daily["datetime"]).dt.date,
                     name="regime")


# ---------------------------------------------------------------------------
# F4.5 趋势状态判定（Kaufman 效率比，Deyun 2026-10-03 决策：ER + 行为 C）
# ---------------------------------------------------------------------------

def kaufman_er(close: pd.Series, period: int = 30) -> pd.Series:
    """Kaufman 效率比 = |C_t - C_{t-n}| / Σ|ΔC|，取值 [0,1]，越大越"直"（趋势）。"""
    net = (close - close.shift(period)).abs()
    noise = close.diff().abs().rolling(period, min_periods=period).sum()
    er = net / noise.replace(0, float("nan"))
    return er.rename("er")


def compute_trend(daily: pd.DataFrame, cfg: dict) -> pd.Series:
    """F4.5 趋势判定（日线）。返回 Series（index=日期）："up"/"down"/"range"。

    规则：
    - ER(30) > 0.35 → 趋势（方向：收盘价>MA60 为 up，否则 down）
    - ER(30) < 0.25 → range
    - 之间 → 保持上一状态（施密特滞后，防鞭打）
    - 涨跌停日（|涨跌幅|≥7%）的 ER 作废，保持上一状态
    - 进入趋势需 raw 方向连续 3 天一致（确认）；退出立即（raw 变 range 或变向）
    - 调用方需 shift(1) 防未来函数。
    """
    t = cfg["trend"]
    frame = daily.copy().reset_index(drop=True)
    close = frame["close"]
    ma60 = close.rolling(t["direction_ma"], min_periods=t["direction_ma"]).mean()
    limit_day = (close / close.shift(1) - 1).abs() >= t["limit_day_threshold"]
    er = kaufman_er(close, t["er_period"])
    er = er.mask(limit_day)  # 涨跌停日 ER 作废

    raw: list[str] = []
    for i in range(len(frame)):
        e = er.iloc[i]
        if pd.isna(e) or pd.isna(ma60.iloc[i]):
            raw.append(raw[-1] if raw else "range")
            continue
        if e > t["er_enter"]:
            raw.append("up" if close.iloc[i] > ma60.iloc[i] else "down")
        elif e < t["er_exit"]:
            raw.append("range")
        else:
            raw.append(raw[-1] if raw else "range")

    states: list[str] = []
    for i, r in enumerate(raw):
        prev = states[-1] if states else "range"
        if prev == "range":
            # 进入：raw 方向连续 confirm_bars 天一致
            if r != "range" and i + 1 >= t["confirm_bars"] and \
                    all(x == r for x in raw[i + 1 - t["confirm_bars"]:i + 1]):
                states.append(r)
            else:
                states.append("range")
        else:
            # 退出：raw 变 range 或变向 → 立即退出
            states.append("range" if r != prev else prev)
    return pd.Series(states, index=pd.to_datetime(daily["datetime"]).dt.date,
                     name="trend")
