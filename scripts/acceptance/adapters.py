"""数据源适配器：source adapter → normalized rows。

设计：
- 适配器只负责"按配置取数"，返回原始行（list[dict]）；标准化在 normalize.py。
- 依赖缺失（未安装 tqsdk/tushare）或凭证缺失时，构造即抛 AdapterUnavailable；
  调用方将其转为 BLOCKED 检查，而不是让整个验收崩溃。
- 凭证只从环境变量读取，绝不打印。
- TqSdkAdapter 为自适应传输：优先 DataDownloader（专业版）；当账号无下载
  权限时自动降级为免费 get_kline_serial（同一交易所数据，实测返回合约全
  历史），降级只判定一次，后续直接走免费通道。
"""
from __future__ import annotations

import os
import tempfile
from abc import ABC, abstractmethod
from datetime import date, datetime, timedelta, timezone
from typing import Any


class AdapterUnavailable(RuntimeError):
    """依赖缺失或凭证缺失：调用方应记 BLOCKED，而非 FAIL。"""


def get_env(*names: str) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


def _is_download_permission_error(exc: Exception) -> bool:
    """天勤"账号不支持下载历史数据"类权限错误的启发式判定。"""
    msg = str(exc)
    return "下载历史数据" in msg or (
        "download" in msg.lower() and "permission" in msg.lower())


class DataAdapter(ABC):
    name: str = "base"

    @abstractmethod
    def fetch_bars(self, contract: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
        """取 [start, end] 的 30 分钟 bars，返回原始行。"""

    def fetch_calendar(self, exchange: str, start: date, end: date) -> set[date]:
        raise AdapterUnavailable(f"{self.name} 不提供交易日历")

    def fetch_mapping(self, continuous: str, start_date: str, end_date: str) -> list[dict[str, str]]:
        raise AdapterUnavailable(f"{self.name} 不提供主力映射")


class TqSdkAdapter(DataAdapter):
    """天勤：自适应传输。

    - pro: DataDownloader 拉 1800 秒样本到临时 CSV，读完即删（需下载权限）。
    - free: get_kline_serial 取合约全历史后按 [start, end] 过滤（免费账号可用，
      2026-10-03 实测：返回合约全生命周期 bars，无 8000 根上限）。
    """
    name = "tqsdk"
    FREE_DATA_LENGTH = 30000

    def __init__(self) -> None:
        try:
            from tqsdk import TqApi, TqAuth  # noqa: F401
        except ImportError as exc:
            raise AdapterUnavailable(f"未安装 tqsdk（{exc.name}）") from exc
        user = get_env("TQ_USER", "TQSDK_USER")
        password = get_env("TQ_PASSWORD", "TQSDK_PASSWORD")
        if not user or not password:
            raise AdapterUnavailable("缺 TqSdk 凭证：请设置 TQ_USER/TQ_PASSWORD（或 TQSDK_USER/TQSDK_PASSWORD）")
        self._user = user
        self._password = password
        self.transport = "pro"
        self._pro_denied = False
        self._api = None  # 免费通道复用的 TqApi

    # ---- 对外接口 ----
    def fetch_bars(self, contract: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
        if not self._pro_denied:
            try:
                return self._fetch_pro(contract, start, end, 1800)
            except Exception as exc:
                if _is_download_permission_error(exc):
                    self._pro_denied = True
                    self.transport = "free"
                else:
                    raise
        return self._fetch_free(contract, self._dt_to_ns(start), self._dt_to_ns(end), 1800)

    def fetch_daily_bars(self, contract: str, start: date, end: date) -> list[dict[str, Any]]:
        """日线 OHLC（起止为 date）。pro: DataDownloader(86400)；free: get_kline_serial(86400)。"""
        start_dt = datetime(start.year, start.month, start.day)
        end_dt = datetime(end.year, end.month, end.day, 23, 59, 59)
        if not self._pro_denied:
            try:
                return self._fetch_pro(contract, start_dt, end_dt, 86400)
            except Exception as exc:
                if _is_download_permission_error(exc):
                    self._pro_denied = True
                    self.transport = "free"
                else:
                    raise
        return self._fetch_free(contract, self._dt_to_ns(start_dt),
                                self._dt_to_ns(end_dt), 86400)

    def fetch_daily(self, contract: str, start: date, end: date) -> list[dict[str, Any]]:
        """日线（免费通道）：返回 [{"date": date, "close_oi": float|None}]。

        用于交易日历推导与换月检测；两种传输下都走免费接口（同一数据源）。
        """
        ns0 = self._dt_to_ns(datetime(start.year, start.month, start.day))
        ns1 = self._dt_to_ns(datetime(end.year, end.month, end.day, 23, 59, 59))
        rows = self._fetch_free(contract, ns0, ns1, 86400)
        out = []
        for row in rows:
            stamp = self._ns_to_dt(int(float(row["datetime"])))
            out.append({"date": stamp.date(),
                        "close_oi": self._as_float(row.get("close_oi"))})
        return sorted(out, key=lambda r: r["date"])

    def close(self) -> None:
        if self._api is not None:
            try:
                self._api.close()
            except Exception:
                pass
            self._api = None

    # ---- 专业版通道 ----
    def _fetch_pro(self, contract: str, start: datetime, end: datetime,
                   duration: int) -> list[dict[str, Any]]:
        import pandas as pd
        from tqsdk import TqApi, TqAuth
        from tqsdk.tools import DataDownloader

        fd, filename = tempfile.mkstemp(prefix="phase15_tq_", suffix=".csv")
        os.close(fd)
        try:
            with TqApi(auth=TqAuth(self._user, self._password)) as api:
                task = DataDownloader(api, contract, duration, start, end, filename)
                while not task.is_finished():
                    api.wait_update()
            frame = pd.read_csv(filename)
            # DataDownloader CSV 列名带合约前缀（如 SHFE.rb2410.close），去前缀以
            # 对齐 normalize 层的字段约定；datetime 列为字符串，由 tq_datetime 解析。
            prefix = contract + "."
            frame = frame.rename(columns={
                col: col[len(prefix):]
                for col in frame.columns if col.startswith(prefix)})
            return frame.to_dict("records")
        finally:
            if os.path.exists(filename):
                os.remove(filename)

    # ---- 免费通道 ----
    def _free_api(self):
        if self._api is None:
            from tqsdk import TqApi, TqAuth
            self._api = TqApi(auth=TqAuth(self._user, self._password))
        return self._api

    def _fetch_free(self, contract: str, ns0: int, ns1: int,
                    duration_seconds: int) -> list[dict[str, Any]]:
        api = self._free_api()
        klines = api.get_kline_serial(contract, duration_seconds,
                                      data_length=self.FREE_DATA_LENGTH)
        self._wait_kline(api, klines)
        frame = klines.dropna(subset=["close"]).copy()
        frame = frame[frame["datetime"].notna()]
        # datetime 列可能是 epoch 纳秒（分钟线）或字符串（日线）；统一转为 ns int
        frame["datetime"] = [self._any_to_ns(v) for v in frame["datetime"]]
        frame = frame[(frame["datetime"] != 0)
                      & (frame["datetime"] >= ns0) & (frame["datetime"] <= ns1)]
        return frame.to_dict("records")

    @staticmethod
    def _any_to_ns(value: Any) -> int:
        s = str(value).strip()
        try:
            return int(float(s))
        except (TypeError, ValueError):
            pass
        # 日线 datetime 是上海墙时间字符串，如 '2024-03-25 09:00:00.000000000'
        stamp = datetime.strptime(s.split(".")[0], "%Y-%m-%d %H:%M:%S")
        return TqSdkAdapter._dt_to_ns(stamp)

    @staticmethod
    def _wait_kline(api, klines, timeout: int = 180) -> None:
        """等到真实 bar 数稳定（而非总行数——免费接口会用空行补齐 data_length）。"""
        import time
        last_real, stable = -1, 0
        deadline = time.time() + timeout
        while time.time() < deadline and stable < 3:
            api.wait_update(min(5, deadline - time.time()))
            try:
                real = int(klines["close"].notna().sum())
            except Exception:
                real = 0
            if real == last_real:
                stable += 1
            else:
                stable, last_real = 0, real

    @staticmethod
    def _dt_to_ns(value: datetime) -> int:
        """naive 上海 wall time → epoch 纳秒（与 normalize.tq_datetime 互逆）。"""
        utc = (value - timedelta(hours=8)).replace(tzinfo=timezone.utc)
        return int(utc.timestamp() * 1_000_000_000)

    @staticmethod
    def _ns_to_dt(nanoseconds: int) -> datetime:
        utc = datetime.fromtimestamp(nanoseconds / 1_000_000_000, tz=timezone.utc)
        return (utc + timedelta(hours=8)).replace(tzinfo=None)

    @staticmethod
    def _as_float(value: Any) -> float | None:
        try:
            result = float(value)
        except (TypeError, ValueError):
            return None
        return result if result == result else None  # 排除 NaN


class TushareAdapter(DataAdapter):
    """Tushare Pro：ft_mins / fut_trade_cal / fut_mapping。"""
    name = "tushare"

    def __init__(self) -> None:
        try:
            import tushare as ts
        except ImportError as exc:
            raise AdapterUnavailable(f"未安装 tushare（{exc.name}）") from exc
        token = get_env("TUSHARE_TOKEN")
        if not token:
            raise AdapterUnavailable("缺 Tushare 凭证：请设置 TUSHARE_TOKEN")
        self._client = ts.pro_api(token)

    def fetch_bars(self, contract: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
        frame = self._client.ft_mins(
            ts_code=contract, freq="30min",
            start_date=start.strftime("%Y-%m-%d %H:%M:%S"),
            end_date=end.strftime("%Y-%m-%d %H:%M:%S"))
        return frame.to_dict("records")

    def fetch_calendar(self, exchange: str, start: date, end: date) -> set[date]:
        frame = self._client.fut_trade_cal(
            exchange=exchange,
            start_date=start.strftime("%Y%m%d"),
            end_date=end.strftime("%Y%m%d"),
            is_open=1)
        return {datetime.strptime(str(row["cal_date"]), "%Y%m%d").date()
                for row in frame.to_dict("records")
                if int(row.get("is_open", 0)) == 1}

    def fetch_mapping(self, continuous: str, start_date: str, end_date: str) -> list[dict[str, str]]:
        frame = self._client.fut_mapping(ts_code=continuous,
                                         start_date=start_date, end_date=end_date)
        rows = [{"trade_date": str(r["trade_date"]),
                 "continuous_symbol": str(r["ts_code"]),
                 "actual_contract": str(r["mapping_ts_code"])}
                for r in frame.to_dict("records")]
        return sorted(rows, key=lambda r: r["trade_date"])


def build_adapter(name: str) -> DataAdapter:
    """按名构造适配器；不可用时抛 AdapterUnavailable（调用方转 BLOCKED）。"""
    if name == "tqsdk":
        return TqSdkAdapter()
    if name == "tushare":
        return TushareAdapter()
    raise ValueError(f"unknown adapter: {name}")
