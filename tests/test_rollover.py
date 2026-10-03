"""换月检测与窗口合约配置测试：纯逻辑，不触网。"""
import json
from datetime import date, timedelta
from pathlib import Path

from acceptance.validation import detect_crossover


def _oi_series(start: date, old_vals, new_vals):
    old, new = {}, {}
    for i, (o, n) in enumerate(zip(old_vals, new_vals)):
        day = start + timedelta(days=i)
        old[day] = o
        new[day] = n
    return old, new


def test_crossover_detected_with_confirmation():
    start = date(2024, 3, 25)
    old, new = _oi_series(start,
                          [1000, 990, 980, 970, 960],
                          [800, 850, 1000, 1010, 1020])
    # 3-27 起新合约持续超过旧合约（需 3 个交易日确认）→ 返回 3-27
    assert detect_crossover(old, new) == date(2024, 3, 27)


def test_single_day_flicker_not_a_crossover():
    start = date(2024, 3, 25)
    old, new = _oi_series(start,
                          [1000, 990, 980, 970, 960],
                          [800, 850, 1000, 900, 910])
    # 仅单日超过 → 不算换月
    assert detect_crossover(old, new) is None


def test_no_crossover_returns_none():
    start = date(2024, 1, 2)
    old, new = _oi_series(start, [1000] * 10, [100] * 10)
    assert detect_crossover(old, new) is None


def test_none_oi_values_ignored():
    start = date(2024, 1, 2)
    old = {start + timedelta(days=i): 1000 for i in range(5)}
    new = {start + timedelta(days=i): (None if i < 3 else 1200) for i in range(5)}
    # 只有连续 2 天有效数据 → 确认不足 3 天 → None（不猜）
    assert detect_crossover(old, new) is None


def test_empty_series_returns_none():
    assert detect_crossover({}, {}) is None


def test_window_contracts_cover_all_windows():
    cfg = json.loads(
        (Path(__file__).resolve().parent.parent / "config" / "data_acceptance.json")
        .read_text(encoding="utf-8"))
    wc = cfg["window_contracts"]
    for window in cfg["windows"]:
        wid = window["id"]
        assert wid in wc, f"window {wid} missing in window_contracts"
        for symbol in window["products"]:
            contract = wc[wid].get(symbol)
            assert contract, f"{wid}/{symbol} has no contract"
            # 合约格式：EXCHANGE.lower代号，如 SHFE.rb2410 / DCE.m2501
            exch, code = contract.split(".")
            assert exch in ("SHFE", "DCE", "CZCE", "CFFEX", "INE", "GFE")
            assert any(code.lower().startswith(p) for p in ("rb", "au", "m"))


def test_rollover_pairs_cover_all_products():
    cfg = json.loads(
        (Path(__file__).resolve().parent.parent / "config" / "data_acceptance.json")
        .read_text(encoding="utf-8"))
    pairs = cfg["rollover_pairs"]
    for product in cfg["products"]:
        symbol = product["symbol"]
        assert symbol in pairs, f"{symbol} missing in rollover_pairs"
        assert pairs[symbol]["old"] != pairs[symbol]["new"]
