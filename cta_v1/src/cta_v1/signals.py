"""F5 开仓组合（信号在 30 分钟 K 线收盘时计算）。

流程（每根 bar，收盘时）：
1. 特征：均线粘合(Q1A) / 持仓量回升(Q3A) / 分时反转(Q4C) / 急涨急跌(Q2B) / 形态(F5.1)
2. 备选触发：(a) 形态信号；(b) 无形态时 均线粘合 AND 量价配合(持仓回升+反转)
   - 中位（mid）时只允许 (a) 形态路径（F4.1：中间看形态）
3. 方向一致性：high→只做空，low→只做多（F4）
4. Q2B：急涨急跌方向不追
5. Q8：所需止损 > 保证金×16.5% → 剔除
6. Q9：止盈目标前有整数关口/前高低/均线压制 → 剔除
7. F2.2：主力持仓量 ≥ 10 万（品种合计的充分条件）否则剔除

输出 generate_signals(...) -> Series(+1/-1/0)，附带 reason 列的 DataFrame。
"""
from __future__ import annotations

import pandas as pd

from .indicators import add_atr, add_ma, intraday_surge, ma_bind, oi_surge, reversal_bars
from .patterns import detect_patterns
from .portfolio import position_lots, position_margin


def add_features(bars: pd.DataFrame, cfg: dict,
                 enabled_patterns: list[str] | None = None) -> pd.DataFrame:
    """计算全部信号特征列（无未来函数）。
    
    enabled_patterns: R1-A 形态开关。None → 用 cfg["patterns"]["r1_enabled"]。
    """
    df = add_ma(bars, cfg["ma"]["periods"])
    df = add_atr(df, cfg["atr"]["period"])
    df["bind3"] = ma_bind(df, [5, 10, 20], cfg["ma"]["bind_3_threshold"],
                          cfg["ma"]["bind_min_bars"])
    df["bind2"] = ma_bind(df, [40, 60], cfg["ma"]["bind_2_threshold"],
                          cfg["ma"]["bind_min_bars"])
    df["ma_bind"] = df["bind3"] & df["bind2"]
    df["oi_surge"] = oi_surge(df["close_oi"], cfg["oi_surge"]["lookback_bars"],
                              cfg["oi_surge"]["multiple"])
    df["reversal"] = reversal_bars(df, cfg["reversal"]["bars"])
    df["surge"] = intraday_surge(df, cfg["intraday_filter"]["bars"],
                                 cfg["intraday_filter"]["atr_multiple"])
    # R1-A: 形态开关。enabled_patterns 参数优先，否则用 cfg。
    # ablation.v1_4p_patterns=True → 只用4种（E0基线）
    if enabled_patterns is None:
        enabled_patterns = cfg["patterns"].get("r1_enabled")
    pat = detect_patterns(df, enabled=enabled_patterns)
    df["pattern_signal"] = pat["pattern_signal"]
    df["pattern_name"] = pat["pattern_name"]
    return df


_FEATURE_CACHE_VER = "v2"  # R1-A: 形态集合纳入缓存键，v1缓存失效


def _bars_fingerprint(bars: pd.DataFrame) -> str:
    """数据指纹：对关键列做整体哈希（防不同数据撞缓存）。"""
    import hashlib
    h = hashlib.md5()
    for col in ("datetime", "open", "high", "low", "close", "volume",
                "open_oi", "close_oi"):
        if col in bars.columns:
            h.update(pd.util.hash_pandas_object(bars[col], index=False).values.tobytes())
    return h.hexdigest()[:16]


def cached_features(product: str, bars: pd.DataFrame, cfg: dict,
                    cache_dir: str | Path | None = None,
                    enabled_patterns: list[str] | None = None) -> pd.DataFrame:
    """特征缓存：与趋势无关，跨回测轮次复用。

    缓存键 = product + 数据指纹 + 形态集合 + 版本；源数据或形态集合变化则自动失效。
    R1-A: E0/E1/E2 用不同形态集合，必须分开缓存。
    """
    from pathlib import Path as _P
    cdir = _P(cache_dir) if cache_dir else _P(__file__).resolve().parents[2] / "data" / "feat_cache"
    cdir.mkdir(parents=True, exist_ok=True)
    fp = _bars_fingerprint(bars)
    pat_key = "_".join(sorted(enabled_patterns)) if enabled_patterns else "all7"
    cpath = cdir / f"{product}_feat_{fp}_{pat_key}_{_FEATURE_CACHE_VER}.pkl"
    if cpath.exists():
        return pd.read_pickle(cpath)
    df = add_features(bars, cfg, enabled_patterns=enabled_patterns)
    df.to_pickle(cpath)
    return df


def _barriers(entry: float, tp: float, df: pd.DataFrame, i: int, cfg: dict,
              direction: int) -> str | None:
    """Q9A：返回阻碍原因，无阻碍返回 None。"""
    lo_i, hi_i = (entry, tp) if direction == 1 else (tp, entry)
    win = df.iloc[max(0, i - cfg["entry_filters"]["sr_lookback_bars"]):i]
    # 整数关口：百位整数边界
    import math
    b = math.ceil(lo_i / 100) * 100
    while b < hi_i:
        return "整数关口"
    # 前高前低
    if direction == 1:
        if lo_i < win["high"].max() < hi_i:
            return "前高"
        for p in cfg["entry_filters"]["ma_resistance"]:
            ma = df[f"ma{p}"].iloc[i]
            if pd.notna(ma) and lo_i < ma < hi_i:
                return f"MA{p}压制"
    else:
        if lo_i < win["low"].min() < hi_i:
            return "前低"
        for p in cfg["entry_filters"]["ma_resistance"]:
            ma = df[f"ma{p}"].iloc[i]
            if pd.notna(ma) and lo_i < ma < hi_i:
                return f"MA{p}支撑"
    return None


def generate_signals(bars: pd.DataFrame, regime: pd.Series, product: str,
                     cfg: dict, trend: pd.Series | None = None,
                     use_feat_cache: bool = True,
                     ablation: dict | None = None,
                     q8_log: list | None = None,
                     q9_log: list | None = None) -> pd.DataFrame:
    """主入口。regime/trend: index=date 的 Series（调用方已 shift(1) 防未来函数）。

    F4.5 趋势市行为（cfg["trend"]["behavior"]）：
    - "with_trend_only" (A)：趋势市只做顺势方向，逆势信号跳过
    - "halt" (B)：趋势市不产生信号
    - "strict" (C)：趋势市开仓需 形态 AND 均线粘合 AND 量价配合，且方向一致

    use_feat_cache=True 时特征走磁盘缓存（跨轮次复用，与趋势无关）。

    ablation: 消融实验 flag dict，支持 disable_q8, disable_q9, long_only, short_only,
        v1_4p_patterns（R1-A E0基线：只用4种原有形态）。
    q8_log: 传入 list 则记录每个 Q8 判定明细（仅分析用，不改变行为）。
    q9_log: 传入 list 则记录每个 Q9 判定明细（仅分析用，不改变行为）。
        R2-A 新增：用于机会替换分析的严格证据。

    返回 DataFrame["signal", "reason"]，index 与 bars 对齐。
    """
    ablation = ablation or {}
    # R1-A: E0基线只用4种形态，E1/E2用7种
    if ablation.get("v1_4p_patterns"):
        _enabled = cfg["patterns"].get("v1_4p_enabled")
    else:
        _enabled = cfg["patterns"].get("r1_enabled")
    if use_feat_cache:
        df = cached_features(product, bars, cfg, enabled_patterns=_enabled)
    else:
        df = add_features(bars, cfg, enabled_patterns=_enabled)
    contracts, risk = cfg["contracts"], cfg["risk"]
    behavior = cfg["trend"]["behavior"]
    mult = contracts[product]["multiplier"]
    signals = pd.Series(0, index=df.index, name="signal")
    reasons = pd.Series("", index=df.index, name="reason")

    dates = pd.to_datetime(df["datetime"]).dt.date
    regime_by_date = dict(zip(regime.index, regime.values))
    trend_by_date = dict(zip(trend.index, trend.values)) if trend is not None else {}
    for i in range(len(df)):
        rg = regime_by_date.get(dates.iloc[i], "mid")
        tr = trend_by_date.get(dates.iloc[i], "range")
        in_trend = tr in ("up", "down")
        # --- F4.5 趋势市行为 B：直接跳过 ---
        if in_trend and behavior == "halt":
            reasons.iloc[i] = "趋势市观望"
            continue
        # --- 备选触发 ---
        pat = int(df["pattern_signal"].iloc[i])
        mv = bool(df["ma_bind"].iloc[i] and df["oi_surge"].iloc[i] and df["reversal"].iloc[i])
        last_up = df["close"].iloc[i] > df["open"].iloc[i]
        mv_dir = 1 if last_up else -1
        cands: list[tuple[int, str]] = []
        if in_trend and behavior == "strict":
            # C：形态 AND 均量价，且方向一致
            if pat != 0 and mv and pat == mv_dir:
                cands.append((pat, f"趋势加严:{df['pattern_name'].iloc[i]}"))
            else:
                reasons.iloc[i] = "趋势市条件不足"
                continue
        else:
            if pat != 0:
                cands.append((pat, f"形态:{df['pattern_name'].iloc[i]}"))
            if mv and rg != "mid":
                cands.append((mv_dir, "均线粘合+量价"))
        if not cands:
            continue
        # --- 方向一致性（F4）+ F4.5 行为 A：趋势市只做顺势 ---
        direction = 0
        src = ""
        for d, s in cands:
            if rg == "high" and d != -1:
                continue
            if rg == "low" and d != 1:
                continue
            if rg == "mid" and not s.startswith("形态") and not s.startswith("趋势加严"):
                continue
            if in_trend and behavior == "with_trend_only":
                if (tr == "up" and d != 1) or (tr == "down" and d != -1):
                    continue
            direction, src = d, s
            break
        if direction == 0:
            reasons.iloc[i] = "方向不一致"
            continue
        # --- Q2B 急涨急跌不追 ---
        if bool(df["surge"].iloc[i]):
            move_up = df["close"].iloc[i] > df["open"].iloc[max(0, i - 2)]
            if (move_up and direction == 1) or (not move_up and direction == -1):
                reasons.iloc[i] = "急涨急跌"
                continue
        # --- F2.2 流动性（充分条件） ---
        if df["close_oi"].iloc[i] < cfg["universe"]["min_product_oi"]:
            reasons.iloc[i] = "持仓量不足"
            continue
        # --- 手数/保证金（比例制基数） ---
        entry = float(df["close"].iloc[i])  # 过滤用收盘价代理入场价
        lots = position_lots(product, entry, contracts)
        if lots <= 0:
            reasons.iloc[i] = "保证金不足1手"
            continue
        margin = position_margin(lots, entry, product, contracts)
        # --- Q8 所需止损过滤（消融 E1 可禁用） ---
        win = df.iloc[max(0, i - cfg["entry_filters"]["sr_lookback_bars"]):i + 1]
        sr = win["low"].min() if direction == 1 else win["high"].max()
        need = abs(entry - sr) * lots * mult
        need_ratio = need / margin if margin > 0 else 0
        if q8_log is not None:
            q8_log.append({
                "product": product,
                "side": "long" if direction == 1 else "short",
                "signal_time": df["datetime"].iloc[i],
                "pattern": src,
                "entry_price": entry,
                "swing_price": sr,
                "technical_stop_distance": abs(entry - sr),
                "lots": lots,
                "margin": margin,
                "need": need,
                "need_margin_ratio": need_ratio,
                "threshold": cfg["entry_filters"]["max_stop_ratio"],
                "filtered": need > margin * cfg["entry_filters"]["max_stop_ratio"],
            })
        # --- Q8 止损过滤 ---
        # 原文依据（PDF第六节"开仓点"）："剔除那些...止损太大的品种"
        # 量化映射假设（mechanical interpretation）：
        #   - "止损太大" := technical stop risk > margin × 16.5%
        #   - 16.5%不是原文数字，是本项目的量化映射假设（=11%×1.5，Q8A决策）
        #   - 不得描述为"路遥原始参数"
        if not ablation.get("disable_q8") and need > margin * cfg["entry_filters"]["max_stop_ratio"]:
            reasons.iloc[i] = "止损太大"
            continue
        # --- Q9 阻碍过滤 ---
        # 原文依据（PDF第六节"开仓点"）："止盈方向有明显阻碍...剔除"
        # 量化解释（mechanical interpretation）：
        #   - "明显阻碍" := 整数关口 / 前20根高低点 / MA20/60压制（Q9A决策）
        #   - 工程假设：阻碍的数学定义、窗口长度均为本项目假设，非原文数字
        # R1-A: ablation.disable_q9=True 时跳过（用于E1/E2增量比较）
        if not ablation.get("disable_q9"):
            tp = entry + direction * (margin * risk["take_profit_ratio"]) / (lots * mult)
            barrier = _barriers(entry, tp, df, i, cfg, direction)
            # R2-A: 记录 Q9 判定明细（仅分析用，不改变行为）
            if q9_log is not None:
                q9_log.append({
                    "product": product,
                    "side": "long" if direction == 1 else "short",
                    "signal_time": df["datetime"].iloc[i],
                    "pattern": src,
                    "entry_price": entry,
                    "target_price": tp,
                    "barrier": barrier,
                    "filtered": barrier is not None,
                })
            if barrier:
                reasons.iloc[i] = f"止盈受阻:{barrier}"
                continue
        elif q9_log is not None:
            # Q9 被消融禁用时也记录（用于 E1/E2 对比：标记为未执行）
            tp = entry + direction * (margin * risk["take_profit_ratio"]) / (lots * mult)
            barrier = _barriers(entry, tp, df, i, cfg, direction)
            q9_log.append({
                "product": product,
                "side": "long" if direction == 1 else "short",
                "signal_time": df["datetime"].iloc[i],
                "pattern": src,
                "entry_price": entry,
                "target_price": tp,
                "barrier": barrier,
                "filtered": False,
                "note": "q9_disabled",
            })
        signals.iloc[i] = direction
        reasons.iloc[i] = src
    # 消融 E5/E6：long_only / short_only
    if ablation.get("long_only"):
        mask = signals == -1
        signals[mask] = 0
        reasons[mask] = "消融:short过滤"
    if ablation.get("short_only"):
        mask = signals == 1
        signals[mask] = 0
        reasons[mask] = "消融:long过滤"
    return pd.DataFrame({"signal": signals, "reason": reasons})
