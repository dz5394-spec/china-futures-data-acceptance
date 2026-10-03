"""portfolio.py（比例制）单测。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cta_v1.portfolio import Position, position_lots, position_margin, trade_levels

CONTRACTS = {
    "RB": {"multiplier": 10, "tick": 1.0, "margin_rate": 0.10,
           "commission": {"type": "notional_ratio", "value": 0.0001}},
}
RISK = {"stop_ratio": 0.11, "breakeven_trigger_ratio": 0.11,
        "take_profit_ratio": 0.22, "max_stop_ratio": 0.165,
        "breakeven_slack_ticks": 5, "gap_slack_ticks": 5}


def test_position_lots_and_ratio_margin():
    # RB 3712：单手保证金 = 3712×10×10% = 3712；手数 = 200000//3712 = 53
    lots = position_lots("RB", 3712.0, CONTRACTS)
    assert lots == 53
    margin = position_margin(lots, 3712.0, "RB", CONTRACTS)
    assert margin == pytest.approx(53 * 3712.0)
    lv = trade_levels(1, 3712.0, lots, "RB", CONTRACTS, RISK)
    # 比例制：止损 = margin×11%，止盈 = margin×22%（非固定 2.2 万/4.4 万）
    assert lv["stop_amount"] == pytest.approx(margin * 0.11)
    assert lv["tp_amount"] == pytest.approx(margin * 0.22)
    assert lv["stop"] == pytest.approx(3712.0 - lv["stop_amount"] / (lots * 10))
    assert lv["tp"] == pytest.approx(3712.0 + lv["tp_amount"] / (lots * 10))


def test_position_stop():
    # 10 手 @100：保证金=10×100×10×0.1=1000；止损额=110 → 止损价 98.9
    lv = trade_levels(1, 100.0, 10, "RB", CONTRACTS, RISK)
    assert lv["stop"] == pytest.approx(98.9)
    pos = Position("RB", 1, 100.0, 10, lv)
    out = pos.update({"high": 99.5, "low": 98.0})
    assert out["reason"] == "stop"
    assert out["price"] == pytest.approx(98.9)


def test_position_breakeven():
    # be_trigger=101.1，tp=102.2；先到 101.5 触发保本（不碰止盈）
    lv = trade_levels(1, 100.0, 10, "RB", CONTRACTS, RISK)
    pos = Position("RB", 1, 100.0, 10, lv)
    assert pos.update({"high": 101.5, "low": 100.5}) is None
    assert pos.be_moved is True
    # 回落破 be_stop=95 → 保本退出
    out = pos.update({"high": 101.0, "low": 94.0})
    assert out["reason"] == "breakeven"
    assert out["price"] == pytest.approx(95.0)


def test_position_tp_short():
    # 做空 10 手 @100：止盈额=220 → 止盈价 97.8
    lv = trade_levels(-1, 100.0, 10, "RB", CONTRACTS, RISK)
    assert lv["tp"] == pytest.approx(97.8)
    pos = Position("RB", -1, 100.0, 10, lv)
    out = pos.update({"high": 99.0, "low": 97.0})
    assert out["reason"] == "take_profit"
