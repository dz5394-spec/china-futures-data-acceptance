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
# F4.5 趋势状态判定（Deyun 2026-10-03 决策：ER 方法 + 行为 C；
#           ADX / MA 为回测对比备选，2026-10-03 实施）
# ---------------------------------------------------------------------------

def kaufman_er(close: pd.Series, period: int = 30) -> pd.Series:
    """Kaufman 效率比 = |C_t - C_{t-n}| / Σ|ΔC|，取值 [0,1]，越大越"直"（趋势）。"""
    net = (close - close.shift(period)).abs()
    noise = close.diff().abs().rolling(period, min_periods=period).sum()
    er = net / noise.replace(0, float("nan"))
    return er.rename("er")


def add_adx(frame: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """Wilder ADX / +DI / -DI（日线）。"""
    out = frame.copy()
    high, low, close = out["high"], out["low"], out["close"]
    prev_high, prev_low, prev_close = high.shift(1), low.shift(1), close.shift(1)
    up_move, down_move = high - prev_high, prev_low - low
    plus_dm = ((up_move > down_move) & (up_move > 0)).astype(float) * up_move
    minus_dm = ((down_move > up_move) & (down_move > 0)).astype(float) * down_move
    tr = pd.concat([high - low, (high - prev_close).abs(),
                    (low - prev_close).abs()], axis=1).max(axis=1)
    alpha = 1.0 / period
    tr_s = tr.ewm(alpha=alpha, min_periods=period, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(alpha=alpha, min_periods=period, adjust=False).mean() / tr_s
    minus_di = 100 * minus_dm.ewm(alpha=alpha, min_periods=period, adjust=False).mean() / tr_s
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, float("nan"))
    out["adx"] = dx.ewm(alpha=alpha, min_periods=period, adjust=False).mean()
    out["plus_di"] = plus_di
    out["minus_di"] = minus_di
    return out


def _raw_from_er(daily: pd.DataFrame, t: dict) -> list[str]:
    """ER 方法的 raw 趋势（带施密特滞后与涨跌停剔除）。"""
    frame = daily.copy().reset_index(drop=True)
    close = frame["close"]
    ma60 = close.rolling(t["direction_ma"], min_periods=t["direction_ma"]).mean()
    limit_day = (close / close.shift(1) - 1).abs() >= t["limit_day_threshold"]
    er = kaufman_er(close, t["er_period"]).mask(limit_day)  # 涨跌停日 ER 作废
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
    return raw


def _raw_from_adx(daily: pd.DataFrame, t: dict) -> list[str]:
    """ADX 方法的 raw 趋势。"""
    frame = add_adx(daily.copy().reset_index(drop=True), t["adx_period"])
    raw: list[str] = []
    for i in range(len(frame)):
        adx = frame["adx"].iloc[i]
        if pd.isna(adx):
            raw.append(raw[-1] if raw else "range")
            continue
        if adx > t["adx_enter"]:
            raw.append("up" if frame["plus_di"].iloc[i] > frame["minus_di"].iloc[i] else "down")
        elif adx < t["adx_exit"]:
            raw.append("range")
        else:
            raw.append(raw[-1] if raw else "range")
    return raw


def _raw_from_ma(daily: pd.DataFrame, t: dict) -> list[str]:
    """均线方法（原方案）的 raw 趋势。"""
    frame = daily.copy().reset_index(drop=True)
    close = frame["close"]
    ma_fast = close.rolling(t["ma_fast"], min_periods=t["ma_fast"]).mean()
    ma_slow = close.rolling(t["ma_slow"], min_periods=t["ma_slow"]).mean()
    raw: list[str] = []
    for i in range(len(frame)):
        if pd.isna(ma_fast.iloc[i]) or pd.isna(ma_slow.iloc[i]):
            raw.append(raw[-1] if raw else "range")
            continue
        c, f, s = close.iloc[i], ma_fast.iloc[i], ma_slow.iloc[i]
        if f > s and c > s:
            raw.append("up")
        elif f < s and c < s:
            raw.append("down")
        else:
            raw.append("range")
    return raw


def _confirm(raw: list[str], confirm_bars: int) -> list[str]:
    """确认状态机：进入需 raw 方向连续 confirm_bars 天一致；退出立即。"""
    states: list[str] = []
    for i, r in enumerate(raw):
        prev = states[-1] if states else "range"
        if prev == "range":
            if r != "range" and i + 1 >= confirm_bars and \
                    all(x == r for x in raw[i + 1 - confirm_bars:i + 1]):
                states.append(r)
            else:
                states.append("range")
        else:
            states.append("range" if r != prev else prev)
    return states


def compute_trend(daily: pd.DataFrame, cfg: dict) -> pd.Series:
    """F4.5 趋势判定（日线）。返回 Series（index=日期）："up"/"down"/"range"。

    cfg["trend"]["method"]: kaufman_er / adx / ma / none（none → 全 range）。
    调用方需 shift(1) 防未来函数。
    """
    t = cfg["trend"]
    method = t.get("method", "kaufman_er")
    if method == "none":
        raw = ["range"] * len(daily)
    elif method == "adx":
        raw = _raw_from_adx(daily, t)
    elif method == "ma":
        raw = _raw_from_ma(daily, t)
    else:
        raw = _raw_from_er(daily, t)
    states = _confirm(raw, t["confirm_bars"])
    return pd.Series(states, index=pd.to_datetime(daily["datetime"]).dt.date,
                     name="trend")
