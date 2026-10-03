"""事件驱动回测引擎（30 分钟 bar）。

- 信号在 bar 收盘计算；下一根 bar 开盘市价开仓（+滑点）
- 同品种同时只持一笔（F1.3）
- 持仓风控走 portfolio.Position（比例制止损/保本/止盈）
- 回测假设见 cta_v1/README.md
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from .portfolio import Position, commission, position_lots, trade_levels
from .regime import compute_regime
from .signals import generate_signals
from .tq import load_bars

SRC = Path(__file__).resolve().parent
CFG_PATH = SRC.parent.parent / "config" / "strategy_v1.json"


def load_config(path: str | Path = CFG_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _slippage(product: str, contracts: dict, ticks: int) -> float:
    return contracts[product]["tick"] * ticks


def backtest_product(product: str, cfg: dict, tq_auth: dict | None = None) -> dict:
    """单品种回测，返回 {trades, equity, summary}。"""
    contracts, risk = cfg["contracts"], cfg["risk"]
    tq_symbol = cfg["tq_continuous"][product]
    bt = cfg["backtest"]
    start = datetime.fromisoformat(bt["data_start"])
    end = datetime.fromisoformat(bt["data_end"])
    sig_start = pd.Timestamp(bt["signal_start"])

    bars = load_bars(product, tq_symbol, start, end, 1800,
                     **(tq_auth or {}))
    daily = load_bars(product, tq_symbol, start, end, 86400,
                      **(tq_auth or {}))
    regime = compute_regime(daily, cfg["regime"]["lookback_trading_days"],
                            cfg["regime"]["trend_threshold"],
                            cfg["regime"]["proximity_fraction"]).shift(1)

    sig = generate_signals(bars, regime, product, cfg)
    bars = bars.copy()
    bars["signal"] = sig["signal"].to_numpy()
    bars["reason"] = sig["reason"].to_numpy()

    slip = _slippage(product, contracts, cfg["execution"]["slippage_ticks"])
    trades: list[dict] = []
    equity = cfg["capital"]["annual_base"]
    equity_curve: list[tuple] = []
    pos: Position | None = None
    pending: dict | None = None  # {"direction", "signal_time", "reason"}

    for i in range(len(bars)):
        row = bars.iloc[i]
        ts = pd.Timestamp(row["datetime"])
        # 1) 执行上一根收盘产生的待开仓（本根开盘价）
        if pending is not None:
            entry_px = float(row["open"]) + (slip if pending["direction"] == 1 else -slip)
            lots = position_lots(product, entry_px, contracts)
            if lots > 0:
                lv = trade_levels(pending["direction"], entry_px, lots, product,
                                  contracts, risk)
                pos = Position(product, pending["direction"], entry_px, lots, lv)
                pos.entry_time = pending["signal_time"]
            pending = None
        # 2) 持仓风控
        if pos is not None:
            out = pos.update({"high": float(row["high"]), "low": float(row["low"])},
                             slippage=slip)
            if out is not None:
                pnl = pos.pnl(out["price"], contracts)
                fee = 2 * commission(product, pos.lots, entry_px, contracts)
                equity += pnl - fee
                trades.append({
                    "product": product, "direction": pos.direction,
                    "entry_time": pos.entry_time, "entry": pos.entry,
                    "exit_time": ts, "exit": out["price"], "reason": out["reason"],
                    "lots": pos.lots, "margin": pos.levels["margin"],
                    "pnl": pnl - fee, "equity": equity,
                })
                pos = None
        # 3) 信号（仅信号期、无持仓时）
        if ts >= sig_start and pos is None and pending is None and int(row["signal"]) != 0:
            pending = {"direction": int(row["signal"]), "signal_time": ts,
                       "reason": row["reason"]}
        if ts >= sig_start:
            equity_curve.append((ts, equity))

    trade_df = pd.DataFrame(trades)
    eq = pd.DataFrame(equity_curve, columns=["datetime", "equity"]).set_index("datetime")
    return {"trades": trade_df, "equity": eq, "summary": _summarize(trade_df, eq, cfg)}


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
    return {
        "trades": len(trades),
        "net_pnl": round(net, 2),
        "return": round(net / base, 4),
        "win_rate": round(len(wins) / len(trades), 4),
        "profit_factor": round(gross_win / gross_loss, 3) if gross_loss > 0 else None,
        "max_drawdown": round(mdd, 2),
        "avg_pnl": round(net / len(trades), 2),
        "by_reason": trades.groupby("reason")["pnl"].agg(["count", "sum"]).round(2).to_dict(),
    }


def run(products: list[str] | None = None, cfg_path: str | Path = CFG_PATH,
        tq_auth: dict | None = None) -> dict:
    """多品种回测（各品种独立资金线；组合汇总为合计）。"""
    cfg = load_config(cfg_path)
    out: dict = {}
    for p in products or cfg["products"]:
        out[p] = backtest_product(p, cfg, tq_auth)
    return out
