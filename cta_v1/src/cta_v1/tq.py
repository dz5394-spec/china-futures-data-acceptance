"""天勤数据下载 + 本地 CSV 缓存。

- 取数走 scripts/acceptance 的 TqSdkAdapter（自适应传输：专业版/试用优先，
  无权限自动降级免费通道），列名前缀已在适配器内处理。
- 缓存按 {product}_{freq}.csv 存放，覆盖则直接读，不重复下载。
- 绝不插值：缓存缺失的区间直接报错，由调用方决定。
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from acceptance.adapters import TqSdkAdapter  # noqa: E402
from acceptance.normalize import tq_datetime  # noqa: E402

CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache"
COLUMNS = ["datetime", "open", "high", "low", "close", "volume", "open_oi", "close_oi"]


def _cache_path(product: str, freq: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / f"{product}_{freq}.csv"


def _rows_to_frame(rows: list[dict]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=COLUMNS)
    frame["datetime"] = frame["datetime"].map(tq_datetime)
    frame = frame.sort_values("datetime").reset_index(drop=True)
    return frame


def load_bars(product: str, tq_symbol: str, start: datetime, end: datetime,
              duration_seconds: int = 1800,
              user: str | None = None, password: str | None = None) -> pd.DataFrame:
    """取 [start, end] 的 K 线（30min 或日线），优先读缓存。

    缓存未覆盖时用天勤下载并追加进缓存。凭证从参数或 TQ_USER/TQ_PASSWORD 环境变量读。
    """
    import os
    freq = "30min" if duration_seconds == 1800 else "daily"
    path = _cache_path(product, freq)
    if path.exists():
        frame = pd.read_csv(path, parse_dates=["datetime"])
        # 按日期判断覆盖（日内首根 bar 是 09:00，不是 00:00）
        if (not frame.empty
                and frame["datetime"].min().date() <= pd.Timestamp(start).date()
                and frame["datetime"].max().date() >= pd.Timestamp(end).date()):
            mask = (frame["datetime"] >= pd.Timestamp(start)) & (frame["datetime"] <= pd.Timestamp(end))
            return frame.loc[mask].reset_index(drop=True)

    user = user or os.getenv("TQ_USER")
    password = password or os.getenv("TQ_PASSWORD")
    if not user or not password:
        raise RuntimeError("缺天勤凭证：请设置 TQ_USER/TQ_PASSWORD（缓存未覆盖所请求区间）")
    os.environ["TQ_USER"], os.environ["TQ_PASSWORD"] = user, password
    adapter = TqSdkAdapter()
    try:
        if duration_seconds == 86400:
            rows = adapter.fetch_daily_bars(tq_symbol, start.date(), end.date())
        else:
            rows = adapter.fetch_bars(tq_symbol, start, end)
    finally:
        adapter.close()
    fresh = _rows_to_frame(rows)
    if path.exists():
        old = pd.read_csv(path, parse_dates=["datetime"])
        merged = (pd.concat([old, fresh], ignore_index=True)
                    .drop_duplicates(subset=["datetime"], keep="last")
                    .sort_values("datetime").reset_index(drop=True))
    else:
        merged = fresh
    merged.to_csv(path, index=False)
    mask = (merged["datetime"] >= pd.Timestamp(start)) & (merged["datetime"] <= pd.Timestamp(end))
    return merged.loc[mask].reset_index(drop=True)
