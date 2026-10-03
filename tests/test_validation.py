"""validation 引擎测试：各类缺陷的检出与分级。"""
from datetime import date, datetime, time

import pytest

from acceptance.models import Category, Status
from acceptance.normalize import annotate_trade_dates
from acceptance.validation import ValidationEngine
from tests.conftest import build_bars


@pytest.fixture
def engine(sample_cfg):
    return ValidationEngine(sample_cfg)


def by_name(results, suffix):
    return next(r for r in results if r.check_name.endswith(suffix))


def test_clean_bars_no_fail(engine, clean_bars):
    results = engine.validate_bars("tqsdk", "RB", "normal_day", clean_bars)
    assert not any(r.status == Status.FAIL for r in results)
    assert by_name(results, "/fields").status == Status.PASS


def test_empty_bars_fail(engine):
    results = engine.validate_bars("tqsdk", "RB", "w", [])
    assert by_name(results, "/bars").status == Status.FAIL


def test_missing_volume_fail_critical(engine):
    bars = build_bars(defects={"null_volume": (3,)})
    r = by_name(engine.validate_bars("tqsdk", "RB", "w", bars), "/fields")
    assert r.status == Status.FAIL
    assert "volume" in r.message


def test_tushare_missing_open_oi_fail_not_inferred(engine):
    bars = build_bars(defects={"null_open_oi": True})
    r = by_name(engine.validate_bars("tushare", "RB", "w", bars), "/fields")
    assert r.status == Status.FAIL  # 如实失败，不补造
    assert "open_oi" in r.message


def test_duplicate_bars_fail(engine):
    bars = build_bars(defects={"dup": (2,)})
    r = by_name(engine.validate_bars("tqsdk", "RB", "w", bars), "/duplicates")
    assert r.status == Status.FAIL
    assert r.evidence["duplicates"] == 1


def test_bad_ohlc_fail(engine):
    bars = build_bars(defects={"bad_ohlc": (4,)})
    r = by_name(engine.validate_bars("tqsdk", "RB", "w", bars), "/ohlc")
    assert r.status == Status.FAIL
    assert r.evidence["invalid_count"] == 1


def test_gap_60min_fail(engine):
    bars = build_bars(defects={"skip": (5,)})  # 缺一根 → 60 分钟断档
    r = by_name(engine.validate_bars("tqsdk", "RB", "w", bars), "/gaps")
    assert r.status == Status.FAIL


def test_off_grid_timestamp_fail(engine):
    bars = build_bars(defects={"off_grid_minute": {2: 15}})
    r = by_name(engine.validate_bars("tqsdk", "RB", "w", bars), "/timestamp")
    assert r.status == Status.FAIL


def test_on_grid_timestamp_blocked_not_guessed(engine, clean_bars):
    # 对齐网格也无法确认 bar 起点/终点语义：BLOCKED，不猜
    r = by_name(engine.validate_bars("tqsdk", "RB", "w", clean_bars), "/timestamp")
    assert r.status == Status.BLOCKED


def test_oi_jump_fail(engine):
    bars = build_bars(defects={"oi_jump_at": (6,)})
    r = by_name(engine.validate_bars("tqsdk", "RB", "w", bars), "/oi_jumps")
    assert r.status == Status.FAIL


def _night_bars():
    bars = build_bars(n=4, start=datetime(2024, 5, 8, 21, 0))
    trading = {date(2024, 5, 8), date(2024, 5, 9)}
    annotate_trade_dates(bars, trading, time(20, 0))
    return bars, trading


def test_night_assignment_pass(engine):
    bars, trading = _night_bars()
    r = by_name(engine.validate_night_assignment("tqsdk", "RB", bars, trading),
                "/night_trade_date")
    assert r.status == Status.PASS


def test_night_assignment_fail_when_same_day(engine):
    bars, trading = _night_bars()
    for b in bars:  # 故意写错归属
        b.trade_date = b.calendar_date
    r = by_name(engine.validate_night_assignment("tqsdk", "RB", bars, trading),
                "/night_trade_date")
    assert r.status == Status.FAIL


def test_night_without_calendar_blocked(engine):
    bars, _ = _night_bars()
    r = by_name(engine.validate_night_assignment("tqsdk", "RB", bars, set()),
                "/night_trade_date")
    assert r.status == Status.BLOCKED


def test_au_cross_midnight_pass(engine):
    bars = build_bars(n=3, start=datetime(2024, 5, 9, 0, 30))
    trading = {date(2024, 5, 8), date(2024, 5, 9)}
    annotate_trade_dates(bars, trading, time(20, 0))
    r = by_name(engine.validate_night_assignment("tqsdk", "AU", bars, trading),
                "/cross_midnight")
    assert r.status == Status.PASS


def test_mapping_empty_blocked(engine):
    results = engine.validate_mapping("RB", [])
    assert by_name(results, "/available").status == Status.BLOCKED


def test_mapping_rollover_detected(engine):
    rows = [
        {"trade_date": "20240327", "continuous_symbol": "RB.SHF",
         "actual_contract": "RB2405.SHF"},
        {"trade_date": "20240328", "continuous_symbol": "RB.SHF",
         "actual_contract": "RB2410.SHF"},
    ]
    results = engine.validate_mapping("RB", rows)
    r = by_name(results, "/rollover")
    assert r.status == Status.PASS
    assert "RB2405.SHF" in r.message and "RB2410.SHF" in r.message


def test_mapping_no_switch_pass(engine):
    rows = [{"trade_date": "20240327", "continuous_symbol": "RB.SHF",
             "actual_contract": "RB2410.SHF"}]
    results = engine.validate_mapping("RB", rows)
    assert by_name(results, "/available").status == Status.PASS
    assert by_name(results, "/rollover").status == Status.PASS
