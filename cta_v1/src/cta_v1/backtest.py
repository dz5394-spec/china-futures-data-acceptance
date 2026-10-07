"""组合级事件驱动回测引擎。

- 账户：100 万共用（F1.1），RB/AU/M 各最多持仓一笔（F1.3）
- 信号在 bar 收盘计算；下一根 bar 开盘市价开仓（+滑点）
- F1.8 回撤熔断：整体权益从峰值回撤 ≥30% → 下一开盘平掉全部持仓，当年停止开仓
- F1.2：权益 < 60 万 → 注资 100 万（峰值同步上调）
- 每笔交易记录入场时的 regime/trend，供后续 A/B/C 与 ER/ADX/MA 对比
- 回测假设见 cta_v1/README.md
"""
from __future__ import annotations

import heapq
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from .portfolio import Position, commission, position_lots, trade_levels
from .regime import compute_regime, compute_trend
from .signals import generate_signals
from .tq import load_bars

SRC = Path(__file__).resolve().parent
CFG_PATH = SRC.parent.parent / "config" / "strategy_v1.json"


def load_config(path: str | Path = CFG_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


class DrawdownControl:
    """F1.8 整体回撤熔断。"""

    def __init__(self, max_dd: float):
        self.max_dd = max_dd
        self.peak = 0.0
        self.halted = False
        self.halt_year: int | None = None
        self.events: list[dict] = []

    def update(self, equity: float, when: pd.Timestamp) -> bool:
        """返回 True 表示本轮触发熔断。次年恢复需显式调用 annual_reset。"""
        if equity > self.peak:
            self.peak = equity
        if not self.halted and self.peak > 0 and \
                (self.peak - equity) / self.peak >= self.max_dd:
            self.halted = True
            self.halt_year = when.year
            self.events.append({"time": when, "equity": equity, "peak": self.peak})
            return True
        return False

    def on_deposit(self, amount: float):
        self.peak += amount

    def annual_reset(self, equity: float):
        """F1.1 年度结算后调用：峰值重置，熔断解除。"""
        self.peak = equity
        self.halted = False
        self.halt_year = None


def _prepare_product(product: str, cfg: dict, tq_auth: dict,
                     q8_log: list | None = None,
                     q9_log: list | None = None) -> pd.DataFrame:
    tq_symbol = cfg["tq_continuous"][product]
    bt = cfg["backtest"]
    start = datetime.fromisoformat(bt["data_start"])
    end = datetime.fromisoformat(bt["data_end"])
    bars = load_bars(product, tq_symbol, start, end, 1800, **tq_auth)
    daily = load_bars(product, tq_symbol, start, end, 86400, **tq_auth)
    regime = compute_regime(daily, cfg["regime"]["lookback_trading_days"],
                            cfg["regime"]["trend_threshold"],
                            cfg["regime"]["proximity_fraction"]).shift(1)
    trend = compute_trend(daily, cfg).shift(1)
    sig = generate_signals(bars, regime, product, cfg, trend=trend,
                           ablation=cfg.get("ablation", {}), q8_log=q8_log,
                           q9_log=q9_log)
    bars = bars.copy()
    bars["signal"] = sig["signal"].to_numpy()
    bars["reason"] = sig["reason"].to_numpy()
    dates = pd.to_datetime(bars["datetime"]).dt.date
    bars["regime"] = dates.map(dict(zip(regime.index, regime.values))).fillna("mid")
    bars["trend"] = dates.map(dict(zip(trend.index, trend.values))).fillna("range")
    return bars


def load_universe(path: str | Path) -> dict:
    """加载全品种 universe.json，返回 {product: spec}（跳过 _ 开头的元信息）。"""
    uni = json.loads(Path(path).read_text(encoding="utf-8"))
    return {p: s for p, s in uni.items()
            if not p.startswith("_") and s.get("_spec_verified")}


def run_portfolio(products: list[str] | None = None, cfg_path: str | Path = CFG_PATH,
                  tq_auth: dict | None = None,
                  universe_path: str | Path | None = None,
                  experiment_id: str | None = None) -> dict:
    """组合回测。返回 {trades, equity, summary, halt_events, blocked_signals, audit}。

    universe_path 传入时：全品种模式，从 universe.json 取品种清单与合约规格，
    并执行 F2.3（同板块≤2）与资金上限（并发持仓≤5，100万/20万）。

    消融实验：cfg 中可选 "ablation" dict，支持：
      disable_q8, disable_f12, disable_f18, disable_breakeven,
      long_only, short_only。默认全部不启用，不改变原有行为。

    R2-A 审计字段（不改变策略行为，仅增加记录）：
    - experiment_id: 实验标识（如 "E2"），用于跨实验对比
    - 每笔 trade 增加: trade_id, signal_id, Q8_status, Q9_status,
      position_slot, experiment_id, config_hash
    - blocked_signals: 被过滤信号列表，每条含 blocked_reason
      （Q8过滤/Q9过滤/信号级其他/portfolio级:sector limit/max position/
       duplicate instrument/risk suspension）
    """
    cfg = load_config(cfg_path)
    ablation = cfg.get("ablation", {})
    tq_auth = tq_auth or {}
    if universe_path is not None:
        uspec = load_universe(universe_path)
        if products is None:
            products = list(uspec)
        for p in products:
            s = uspec[p]
            cfg["contracts"][p] = {
                "multiplier": s["multiplier"], "tick": s["tick"],
                "margin_rate": s["margin_rate"], "commission": s["commission"],
            }
            cfg["universe"]["sectors"][p] = s["sector"]
            cfg["tq_continuous"][p] = s["tq"]
    products = products or cfg["products"]
    contracts, risk = cfg["contracts"], cfg["risk"]
    sectors = cfg["universe"]["sectors"]
    max_per_sector = cfg["universe"]["max_per_sector"]
    max_concurrent = cfg["capital"].get("max_concurrent", 5)
    bt = cfg["backtest"]
    sig_start = pd.Timestamp(bt["signal_start"])
    slip = {p: contracts[p]["tick"] * cfg["execution"]["slippage_ticks"] for p in products}

    # R2-A 审计：Q8/Q9 判定日志 + 配置哈希
    import hashlib
    config_hash = hashlib.sha256(
        json.dumps(cfg, sort_keys=True, ensure_ascii=False, default=str).encode()
    ).hexdigest()[:16]
    q8_log: list = []
    q9_log: list = []
    data = {p: _prepare_product(p, cfg, tq_auth, q8_log=q8_log, q9_log=q9_log)
            for p in products}
    # Q8/Q9 状态索引：(product, signal_time) -> 明细
    q8_by_signal = {(e["product"], pd.Timestamp(e["signal_time"])): e for e in q8_log}
    q9_by_signal = {(e["product"], pd.Timestamp(e["signal_time"])): e for e in q9_log}
    # 合并时间线：(timestamp, product, idx)
    heap: list[tuple] = []
    for p in products:
        df = data[p]
        for i in df.index:
            heapq.heappush(heap, (pd.Timestamp(df["datetime"].iloc[i]), p, int(i)))

    base = cfg["capital"]["annual_base"]
    equity = float(base)
    realized = 0.0
    positions: dict[str, Position | None] = {p: None for p in products}
    pending: dict[str, dict | None] = {p: None for p in products}
    unrealized: dict[str, float] = {p: 0.0 for p in products}
    ddc = DrawdownControl(cfg["drawdown"]["max_drawdown"])
    ddc.peak = equity
    trades: list[dict] = []
    equity_curve: list[tuple] = []
    halt_closing: dict[str, bool] = {p: False for p in products}
    last_date: pd.Timestamp | None = None
    injection_events: list[dict] = []  # F1.2审计：记录每次注资
    # R2-A 审计：被组合层过滤的信号 + trade_id 计数器
    blocked_signals: list[dict] = []
    trade_id_counter = 0

    def close_position(p: str, px: float, ts: pd.Timestamp, reason: str):
        nonlocal equity, realized, trade_id_counter
        pos = positions[p]
        assert pos is not None
        pnl = pos.pnl(px, contracts)
        fee = 2 * commission(p, pos.lots, pos.entry, contracts)
        net = pnl - fee
        realized += net
        equity = base + realized + sum(unrealized.values())
        trade_id_counter += 1
        # R2-A 审计字段：Q8/Q9 状态从判定日志回查
        _sig_key = (p, pd.Timestamp(pos.entry_time))
        _q8 = q8_by_signal.get(_sig_key)
        _q9 = q9_by_signal.get(_sig_key)
        # position_slot: 开仓时并发持仓数（含本笔）-1 = 本笔的 slot 索引
        _n_open_at_entry = getattr(pos, "n_open_at_entry", None)
        trades.append({
            # R2-A 审计字段
            "trade_id": trade_id_counter,
            "signal_id": f"{p}_{pd.Timestamp(pos.entry_time).strftime('%Y%m%d_%H%M')}",
            "experiment_id": experiment_id,
            "config_hash": config_hash,
            "Q8_status": ("filtered" if _q8 and _q8.get("filtered")
                          else "passed" if _q8 else "n/a"),
            "Q9_status": ("filtered" if _q9 and _q9.get("filtered")
                          else "passed" if _q9 and not _q9.get("note")
                          else "disabled" if _q9 and _q9.get("note") == "q9_disabled"
                          else "n/a"),
            "position_slot": _n_open_at_entry,
            # 原有字段
            "product": p, "direction": pos.direction,
            "entry_time": pos.entry_time, "entry": pos.entry,
            "exit_time": ts, "exit": px, "reason": reason,
            "lots": pos.lots, "margin": pos.levels["margin"],
            "regime": pos.entry_regime, "trend": pos.entry_trend,
            "pattern": getattr(pos, "entry_pattern", "unknown"),
            "pnl": net, "equity": equity,
        })
        positions[p] = None
        unrealized[p] = 0.0

    while heap:
        ts, p, i = heapq.heappop(heap)
        row = data[p].iloc[i]
        o, h, lo, c = (float(row[k]) for k in ("open", "high", "low", "close"))
        s = slip[p]

        # 熔断平仓（下一根开盘）
        if halt_closing[p] and positions[p] is not None:
            d = positions[p].direction
            close_position(p, o + (s if d == -1 else -s), ts, "drawdown_halt")
            halt_closing[p] = False
            continue

        # 开仓执行（上一根收盘信号 → 本根开盘）
        if pending[p] is not None and positions[p] is None and not ddc.halted:
            d = pending[p]["direction"]
            # F2.3 同板块≤2；资金上限：并发持仓≤max_concurrent
            sec = sectors.get(p)
            n_sec = sum(1 for q, ps in positions.items()
                        if ps is not None and sectors.get(q) == sec)
            n_open = sum(1 for ps in positions.values() if ps is not None)
            if n_sec >= max_per_sector or n_open >= max_concurrent:
                # R2-A 审计：记录组合层过滤（不改变行为）
                _blk_reason = ("sector limit" if n_sec >= max_per_sector
                               else "max position")
                blocked_signals.append({
                    "product": p,
                    "signal_id": f"{p}_{pd.Timestamp(pending[p]['signal_time']).strftime('%Y%m%d_%H%M')}",
                    "signal_time": pending[p]["signal_time"],
                    "direction": d,
                    "pattern": pending[p].get("reason", ""),
                    "regime": pending[p].get("regime", ""),
                    "blocked_reason": _blk_reason,
                    "blocked_stage": "portfolio",
                    "experiment_id": experiment_id,
                })
                pending[p] = None  # 条件不满足，信号作废
            else:
                entry_px = o + (s if d == 1 else -s)
                lots = position_lots(p, entry_px, contracts)
                if lots > 0:
                    lv = trade_levels(d, entry_px, lots, p, contracts, risk)
                    pos = Position(p, d, entry_px, lots, lv)
                    pos.entry_time = pending[p]["signal_time"]
                    pos.entry_regime = pending[p]["regime"]
                    pos.entry_trend = pending[p]["trend"]
                    pos.n_open_at_entry = n_open  # R2-A: 开仓时已有持仓数
                    # 提取 pattern_type（诊断用，不改变交易逻辑）
                    # pending reason 格式: "形态:double_top" / "趋势加严:hs_top" / "均线粘合+量价"
                    _pr = pending[p].get("reason", "")
                    if ":" in _pr:
                        pos.entry_pattern = _pr.split(":", 1)[1]
                    else:
                        pos.entry_pattern = _pr if _pr else "unknown"
                    positions[p] = pos
                pending[p] = None

        # 持仓风控
        pos = positions[p]
        if pos is not None:
            out = pos.update({"high": h, "low": lo}, slippage=s,
                               disable_breakeven=ablation.get("disable_breakeven", False))
            # 更新浮动盈亏
            unrealized[p] = pos.pnl(c, contracts)
            if out is not None:
                close_position(p, out["price"], ts, out["reason"])
        else:
            unrealized[p] = 0.0

        # 信号（仅信号期、无持仓、未熔断）
        # H1 诊断：禁止 High regime Short（不改变正式策略）
        _sig = int(row["signal"])
        _ban_hs = ablation.get("ban_high_short") and _sig == -1 and row["regime"] == "high"
        if ts >= sig_start and positions[p] is None and pending[p] is None \
                and not ddc.halted and _sig != 0 and not _ban_hs:
            pending[p] = {"direction": _sig, "signal_time": ts,
                          "reason": row["reason"], "regime": row["regime"],
                          "trend": row["trend"]}

        # 权益与熔断检查（每个事件后）
        equity = base + realized + sum(unrealized.values())
        if ts >= sig_start:
            # F1.8 跨年恢复：熔断年份已过则解除熔断（审计修复 2026-10-03）
            if not ablation.get("disable_f18"):
                if ddc.halted and ddc.halt_year is not None and ts.year > ddc.halt_year:
                    ddc.annual_reset(equity)
                if ddc.update(equity, ts):
                    for q in products:
                        if positions[q] is not None:
                            halt_closing[q] = True
                        pending[q] = None
            # F1.2 年中加金（消融 E2 可禁用）
            if not ablation.get("disable_f12") and equity < cfg["capital"]["add_capital_trigger"]:
                injection_events.append({
                    "time": ts,
                    "equity_before": equity,
                    "amount": cfg["capital"]["add_capital_amount"],
                    "equity_after": equity + cfg["capital"]["add_capital_amount"],
                    "peak_before": ddc.peak,
                })
                equity += cfg["capital"]["add_capital_amount"]
                base += cfg["capital"]["add_capital_amount"]
                ddc.on_deposit(cfg["capital"]["add_capital_amount"])
            if last_date is None or ts.date() != last_date.date():
                equity_curve.append((ts, equity))
                last_date = ts

    trade_df = pd.DataFrame(trades)
    eq = pd.DataFrame(equity_curve, columns=["datetime", "equity"]).set_index("datetime")
    # R2-A: 信号级被过滤的（从 reason 列提取，含 Q8/Q9/其他）
    signal_blocked = []
    for p in products:
        df = data[p]
        # signal==0 但 reason 非空 = 被信号级过滤
        mask = (df["signal"] == 0) & (df["reason"] != "")
        for _, row in df[mask].iterrows():
            _r = str(row["reason"])
            if _r.startswith("止损太大"):
                _br = "Q8过滤"
            elif _r.startswith("止盈受阻"):
                _br = "Q9过滤"
            elif _r == "急涨急跌":
                _br = "急涨急跌过滤"
            elif _r == "持仓量不足":
                _br = "流动性过滤"
            elif _r == "保证金不足1手":
                _br = "保证金不足"
            elif _r == "趋势市观望":
                _br = "regime过滤"
            elif _r.startswith("消融"):
                _br = "消融过滤"
            else:
                _br = f"其他:{_r}"
            signal_blocked.append({
                "product": p,
                "signal_id": f"{p}_{pd.Timestamp(row['datetime']).strftime('%Y%m%d_%H%M')}",
                "signal_time": row["datetime"],
                "direction": None,  # 信号级过滤时方向未知（未通过形态判定）
                "pattern": _r,
                "regime": row["regime"],
                "blocked_reason": _br,
                "blocked_stage": "signal",
                "experiment_id": experiment_id,
            })
    all_blocked = signal_blocked + blocked_signals
    blocked_df = pd.DataFrame(all_blocked)
    return {"trades": trade_df, "equity": eq,
            "summary": _summarize(trade_df, eq, cfg),
            "halt_events": ddc.events,
            "injection_events": injection_events,
            # R2-A 审计输出
            "blocked_signals": blocked_df,
            "q8_log": pd.DataFrame(q8_log),
            "q9_log": pd.DataFrame(q9_log),
            "audit": {
                "experiment_id": experiment_id,
                "config_hash": config_hash,
                "n_trades": len(trades),
                "n_blocked": len(all_blocked),
            }}


def _summarize(trades: pd.DataFrame, eq: pd.DataFrame, cfg: dict) -> dict:
    base = cfg["capital"]["annual_base"]
    if trades.empty:
        return {"trades": 0, "net_pnl": 0.0, "return": 0.0}
    net = float(trades["pnl"].sum())
    wins = trades[trades["pnl"] > 0]
    gross_win = float(wins["pnl"].sum())
    gross_loss = float(-trades[trades["pnl"] <= 0]["pnl"].sum())
    roll_max = eq["equity"].cummax()
    mdd = float((eq["equity"] - roll_max).min())
    out = {
        "trades": len(trades),
        "net_pnl": round(net, 2),
        "return": round(net / base, 4),
        "win_rate": round(len(wins) / len(trades), 4),
        "profit_factor": round(gross_win / gross_loss, 3) if gross_loss > 0 else None,
        "max_drawdown": round(mdd, 2),
        "avg_pnl": round(net / len(trades), 2),
        "by_reason": trades.groupby("reason")["pnl"].agg(["count", "sum"]).round(2).to_dict(),
        "by_regime": trades.groupby("regime")["pnl"].agg(["count", "sum"]).round(2).to_dict(),
        "by_trend": trades.groupby("trend")["pnl"].agg(["count", "sum"]).round(2).to_dict(),
        "by_product": trades.groupby("product")["pnl"].agg(["count", "sum"]).round(2).to_dict(),
    }
    return out


def run(products: list[str] | None = None, cfg_path: str | Path = CFG_PATH,
        tq_auth: dict | None = None) -> dict:
    """多品种组合回测入口。"""
    return run_portfolio(products, cfg_path, tq_auth)
