"""Synthetic fixtures：只测程序逻辑，绝不能当作真实数据验收结果。"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from acceptance.models import Bar


def build_bars(n: int = 10,
               start: datetime = datetime(2024, 5, 8, 9, 0),
               step_minutes: int = 30,
               contract: str = "RB2410.SHF",
               base_price: float = 3800.0,
               base_oi: float = 150000.0,
               open_oi: float | None = 149000.0,
               defects: dict | None = None) -> list[Bar]:
    """构造 n 根合成 30 分钟 bar；defects 可注入各类缺陷。"""
    defects = defects or {}
    bars: list[Bar] = []
    ts = start
    for i in range(n):
        if i in defects.get("skip", ()):  # 缺失整根（制造断档）
            ts += timedelta(minutes=step_minutes)
            continue
        minute = defects.get("off_grid_minute", {}).get(i)
        stamp = ts.replace(minute=minute) if minute is not None else ts
        o, h, l, c = (base_price + i, base_price + i + 5,
                      base_price + i - 3, base_price + i + 2)
        if i in defects.get("bad_ohlc", ()):  # high < close
            h = c - 10
        if i in defects.get("null_close", ()):
            c = None
        if i in defects.get("null_volume", ()):
            vol = None
        else:
            vol = 1000.0 + i * 10
        oi = base_oi + i * 100
        if i in defects.get("oi_jump_at", ()):  # 收盘 OI 翻倍
            oi = base_oi * 2.2
        bars.append(Bar(contract=contract, timestamp=stamp, open=o, high=h,
                        low=l, close=c, volume=vol,
                        open_oi=None if defects.get("null_open_oi") else open_oi,
                        close_oi=oi))
        ts += timedelta(minutes=step_minutes)
    for i in defects.get("dup", ()):  # 重复某根的时间戳
        bars.append(bars[i])
    return sorted(bars, key=lambda b: b.timestamp)


@pytest.fixture
def clean_bars() -> list[Bar]:
    return build_bars()


@pytest.fixture
def cfg_thresholds() -> dict:
    return {"minor_price_relative_difference": 0.0001,
            "minor_oi_relative_difference": 0.01,
            "minor_volume_relative_difference": 0.01,
            "oi_jump_relative_threshold": 0.5,
            "oi_jump_minimum_base": 100}


@pytest.fixture
def sample_cfg(cfg_thresholds) -> dict:
    return {"frequency_seconds": 1800,
            "night_session_start": "20:00",
            "thresholds": cfg_thresholds,
            "products": [],
            "windows": []}
