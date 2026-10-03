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
