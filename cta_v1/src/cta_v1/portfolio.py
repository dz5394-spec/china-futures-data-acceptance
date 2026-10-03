"""F1 资金管理（比例制，Deyun 2026-10-03 纠正）。

- 止损 = 该笔持仓实际保证金 × 11%；止盈 = ×22%；保本触发 = ×11%
- Q8 剔除线 = ×16.5%（=11%×1.5）
- 每笔持仓独立计算：手数→实际保证金→金额→价位距离
"""
from __future__ import annotations

from dataclasses import dataclass, field

STANDARD_MARGIN = 200_000


def position_lots(product: str, price: float, contracts: dict) -> int:
    """F1.3：手数 = 200000 ÷（开仓价×合约乘数×保证金率），向下取整。买不起 1 手返回 0。"""
    spec = contracts[product]
    lots = int(STANDARD_MARGIN // (price * spec["multiplier"] * spec["margin_rate"]))
    return max(lots, 0)


def position_margin(lots: int, price: float, product: str, contracts: dict) -> float:
    """该笔持仓实际占用保证金。"""
    spec = contracts[product]
    return lots * price * spec["multiplier"] * spec["margin_rate"]


def trade_levels(direction: int, entry: float, lots: int, product: str,
                 contracts: dict, risk: dict, tick_slack: bool = True) -> dict:
    """计算止损/保本触发/止盈价位（比例制）。

    direction: +1 做多 / -1 做空。
    返回 {margin, stop_amount, tp_amount, stop, be_trigger, tp}。
    """
    spec = contracts[product]
    margin = position_margin(lots, entry, product, contracts)
    stop_amount = margin * risk["stop_ratio"]
    tp_amount = margin * risk["take_profit_ratio"]
    per_point = lots * spec["multiplier"]
    stop_dist = stop_amount / per_point
    tp_dist = tp_amount / per_point
    slack = spec["tick"] * risk["breakeven_slack_ticks"] if tick_slack else 0.0
    if direction == 1:
        return {"margin": margin, "stop_amount": stop_amount, "tp_amount": tp_amount,
                "stop": entry - stop_dist, "be_trigger": entry + stop_dist,
                "be_stop": entry - slack, "tp": entry + tp_dist}
    else:
        return {"margin": margin, "stop_amount": stop_amount, "tp_amount": tp_amount,
                "stop": entry + stop_dist, "be_trigger": entry - stop_dist,
                "be_stop": entry + slack, "tp": entry - tp_dist}


@dataclass
class Position:
    """一笔持仓的风控状态机（F1.4/F1.5/Q7）。"""
    product: str
    direction: int  # +1/-1
    entry: float
    lots: int
    levels: dict
    be_moved: bool = False
    exit_info: dict | None = None

    def update(self, bar: dict, slippage: float = 0.0,
               disable_breakeven: bool = False) -> dict | None:
        """用一根 30min bar 更新；返回退出信息或 None。

        保守假设：同 bar 内止损与止盈同时触发按止损计。
        disable_breakeven=True 时跳过保本移动（消融实验 E4）。
        """
        if self.exit_info is not None:
            return self.exit_info
        d = self.direction
        hi, lo = bar["high"], bar["low"]
        lv = self.levels
        stop = lv["be_stop"] if self.be_moved else lv["stop"]
        # 保本移动（F1.5）
        if not self.be_moved and not disable_breakeven:
            touched = (hi >= lv["be_trigger"]) if d == 1 else (lo <= lv["be_trigger"])
            if touched:
                self.be_moved = True
                stop = lv["be_stop"]
        # 退出判定（止损优先）
        hit_stop = (lo <= stop) if d == 1 else (hi >= stop)
        hit_tp = (hi >= lv["tp"]) if d == 1 else (lo <= lv["tp"])
        if hit_stop:
            px = stop - slippage if d == 1 else stop + slippage
            self.exit_info = {"price": px, "reason": "breakeven" if self.be_moved else "stop"}
        elif hit_tp:
            px = lv["tp"] - slippage if d == 1 else lv["tp"] + slippage
            self.exit_info = {"price": px, "reason": "take_profit"}
        return self.exit_info

    def pnl(self, exit_price: float, contracts: dict) -> float:
        per_point = self.lots * contracts[self.product]["multiplier"]
        return self.direction * (exit_price - self.entry) * per_point


def commission(product: str, lots: int, price: float, contracts: dict) -> float:
    """单边手续费（假设值，见 README）。"""
    spec = contracts[product]["commission"]
    if spec["type"] == "per_lot":
        return spec["value"] * lots
    return spec["value"] * lots * price * contracts[product]["multiplier"]
