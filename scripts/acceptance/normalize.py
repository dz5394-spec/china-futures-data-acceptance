"""数据源行 → 标准化 Bar，以及交易日归属标注。

核心诚实规则：
- Tushare ft_mins 只有收盘 OI（oi），没有原生 open_oi：记为 None，绝不用前一根推算。
- trade_date 绝不拿 datetime 的自然日直接当交易日；夜盘（>= night_start）
  归属下一实际交易日，归属依据来自交易日历（Tushare fut_trade_cal）。
"""
from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta
from typing import Any, Iterable

from .models import Bar


def parse_dt(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")


def as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def tq_datetime(value: Any) -> datetime:
    """TqSdk 的 datetime 列可能是 epoch 纳秒（分钟线）或
    'YYYY-MM-DD HH:MM:SS.fffffffff' 字符串（日线/连续合约）；
    统一转为上海 wall time（naive）。"""
    from datetime import timezone
    s = str(value).strip()
    try:
        numeric = int(float(s))
    except (TypeError, ValueError):
        numeric = None
    if numeric is not None:
        utc = datetime.fromtimestamp(numeric / 1_000_000_000, tz=timezone.utc)
        return (utc + timedelta(hours=8)).replace(tzinfo=None)
    base = s.split(".")[0]
    return datetime.strptime(base, "%Y-%m-%d %H:%M:%S")


def source_contract_to_tq(ts_code: str) -> str:
    """如 RB2410.SHF → TqSdk 的 SHFE.rb2410 形式。"""
    code, suffix = ts_code.split(".", 1)
    exchange = {"SHF": "SHFE", "DCE": "DCE", "CZC": "CZCE",
                "CFX": "CFFEX", "INE": "INE", "GFE": "GFEX"}.get(suffix.upper(), suffix.upper())
    return f"{exchange}.{code.lower()}"


def normalize_bars(source: str, rows: Iterable[dict[str, Any]], contract: str) -> list[Bar]:
    """把单源原始行转为标准化 Bar 列表（按时间排序）。"""
    bars: list[Bar] = []
    for row in rows:
        if source == "tqsdk":
            timestamp = tq_datetime(row.get("datetime"))
            open_oi, close_oi = row.get("open_oi"), row.get("close_oi")
            volume = row.get("volume")
        elif source == "tushare":
            timestamp = parse_dt(str(row["trade_time"]))
            # ft_mins 只暴露 bar 结束时 OI；不推导 open_oi。
            open_oi, close_oi, volume = None, row.get("oi"), row.get("vol")
        else:
            raise ValueError(f"unknown source: {source}")
        bars.append(Bar(
            contract=contract,
            timestamp=timestamp,
            open=as_float(row.get("open")),
            high=as_float(row.get("high")),
            low=as_float(row.get("low")),
            close=as_float(row.get("close")),
            volume=as_float(volume),
            open_oi=as_float(open_oi),
            close_oi=as_float(close_oi),
        ))
    return sorted(bars, key=lambda b: b.timestamp)


def next_trade_day(day: date, trading_days: set[date], limit: int = 15) -> date | None:
    candidate = day + timedelta(days=1)
    for _ in range(limit):
        if candidate in trading_days:
            return candidate
        candidate += timedelta(days=1)
    return None


def annotate_trade_dates(bars: list[Bar], trading_days: set[date], night_start: time) -> None:
    """就地标注 bar_timestamp / calendar_date / trade_date。"""
    for bar in bars:
        stamp = bar.timestamp
        calendar_day = stamp.date()
        if stamp.time() >= night_start:
            assigned = next_trade_day(calendar_day, trading_days)
        else:
            assigned = calendar_day
        bar.bar_timestamp = stamp.strftime("%Y-%m-%d %H:%M:%S")
        bar.calendar_date = calendar_day.isoformat()
        bar.trade_date = assigned.isoformat() if assigned else None
