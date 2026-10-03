"""normalize 模块测试：时间转换、字段映射、交易日归属。"""
from datetime import date, datetime, time, timedelta

from acceptance.normalize import (annotate_trade_dates, as_float,
                                  normalize_bars, parse_dt,
                                  source_contract_to_tq, tq_datetime)


def test_tq_datetime_epoch_ns_to_shanghai():
    # 2024-05-08 01:00:00 UTC 的 epoch 纳秒 → 上海 09:00
    from datetime import timezone
    stamp_utc = datetime(2024, 5, 8, 1, 0, tzinfo=timezone.utc)
    ns = int(stamp_utc.timestamp() * 1_000_000_000)
    assert tq_datetime(ns) == datetime(2024, 5, 8, 9, 0)


def test_tq_datetime_string_daily_and_continuous():
    # 日线/连续合约的 datetime 是上海墙时间字符串
    assert tq_datetime("2024-03-25 09:00:00.000000000") == datetime(2024, 3, 25, 9, 0)
    assert tq_datetime("2024-05-08 09:00:00") == datetime(2024, 5, 8, 9, 0)


def test_normalize_bars_accepts_prefixed_columns():
    # DataDownloader CSV 列名带合约前缀；适配器去前缀后 normalize 应正常解析
    rows = [{"datetime": "2024-05-08 09:00:00.000000000",
             "open": 3716, "high": 3718, "low": 3711, "close": 3712,
             "volume": 99247, "open_oi": 1831353, "close_oi": 1840781}]
    bars = normalize_bars("tqsdk", rows, "SHFE.rb2410")
    assert len(bars) == 1
    assert bars[0].timestamp == datetime(2024, 5, 8, 9, 0)
    assert bars[0].open == 3716 and bars[0].close_oi == 1840781


def test_source_contract_to_tq():
    assert source_contract_to_tq("RB2410.SHF") == "SHFE.rb2410"
    assert source_contract_to_tq("M2409.DCE") == "DCE.m2409"


def test_normalize_tushare_open_oi_never_inferred():
    rows = [{"trade_time": "2024-05-08 09:00:00", "open": "3800", "high": "3810",
             "low": "3790", "close": "3805", "vol": "1200", "oi": "150000"}]
    bars = normalize_bars("tushare", rows, "RB2410.SHF")
    assert bars[0].open_oi is None  # 不补造
    assert bars[0].close_oi == 150000.0
    assert bars[0].volume == 1200.0


def test_normalize_tqsdk_fields():
    from datetime import timezone
    stamp_utc = datetime(2024, 5, 8, 1, 0, tzinfo=timezone.utc)
    ns = int(stamp_utc.timestamp() * 1_000_000_000)
    rows = [{"datetime": ns, "open": 3800, "high": 3810, "low": 3790,
             "close": 3805, "volume": 1200, "open_oi": 149000, "close_oi": 150000}]
    bars = normalize_bars("tqsdk", rows, "SHFE.rb2410")
    assert bars[0].timestamp == datetime(2024, 5, 8, 9, 0)
    assert bars[0].open_oi == 149000.0


def test_as_float_invalid():
    assert as_float("") is None
    assert as_float(None) is None
    assert as_float("nan") is None
    assert as_float("12.5") == 12.5


def test_annotate_day_bar_trade_date():
    from acceptance.models import Bar
    bars = [Bar("X", datetime(2024, 5, 8, 10, 0), 1, 2, 0.5, 1.5, 10, 5, 6)]
    trading = {date(2024, 5, 8), date(2024, 5, 9)}
    annotate_trade_dates(bars, trading, time(20, 0))
    assert bars[0].trade_date == "2024-05-08"
    assert bars[0].calendar_date == "2024-05-08"


def test_annotate_night_bar_next_trade_day():
    from acceptance.models import Bar
    bars = [Bar("X", datetime(2024, 5, 8, 21, 0), 1, 2, 0.5, 1.5, 10, 5, 6)]
    trading = {date(2024, 5, 8), date(2024, 5, 9)}
    annotate_trade_dates(bars, trading, time(20, 0))
    assert bars[0].trade_date == "2024-05-09"  # 夜盘归属下一交易日
    assert bars[0].calendar_date == "2024-05-08"


def test_annotate_cross_midnight_belongs_to_calendar_date():
    from acceptance.models import Bar
    bars = [Bar("X", datetime(2024, 5, 9, 1, 0), 1, 2, 0.5, 1.5, 10, 5, 6)]
    trading = {date(2024, 5, 8), date(2024, 5, 9)}
    annotate_trade_dates(bars, trading, time(20, 0))
    assert bars[0].trade_date == "2024-05-09"
    assert bars[0].calendar_date == "2024-05-09"


def test_annotate_without_calendar_night_unassigned():
    from acceptance.models import Bar
    bars = [Bar("X", datetime(2024, 5, 8, 21, 0), 1, 2, 0.5, 1.5, 10, 5, 6)]
    annotate_trade_dates(bars, set(), time(20, 0))
    assert bars[0].trade_date is None  # 无日历时不硬归属


def test_parse_dt():
    assert parse_dt("2024-05-08 09:00:00") == datetime(2024, 5, 8, 9, 0)
