"""数据源适配器：source adapter → normalized rows。

设计：
- 适配器只负责"按配置取数"，返回原始行（list[dict]）；标准化在 normalize.py。
- 依赖缺失（未安装 tqsdk/tushare）或凭证缺失时，构造即抛 AdapterUnavailable；
  调用方将其转为 BLOCKED 检查，而不是让整个验收崩溃。
- 凭证只从环境变量读取，绝不打印。
"""
from __future__ import annotations

import os
import tempfile
from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import Any


class AdapterUnavailable(RuntimeError):
    """依赖缺失或凭证缺失：调用方应记 BLOCKED，而非 FAIL。"""


def get_env(*names: str) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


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
    """天勤：DataDownloader 拉 1800 秒样本到临时 CSV，读完即删。"""
    name = "tqsdk"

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

    def fetch_bars(self, contract: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
        import pandas as pd
        from tqsdk import TqApi, TqAuth
        from tqsdk.tools import DataDownloader

        fd, filename = tempfile.mkstemp(prefix="phase15_tq_", suffix=".csv")
        os.close(fd)
        try:
            with TqApi(auth=TqAuth(self._user, self._password)) as api:
                task = DataDownloader(api, contract, 1800, start, end, filename)
                while not task.is_finished():
                    api.wait_update()
            frame = pd.read_csv(filename)
            return frame.to_dict("records")
        finally:
            if os.path.exists(filename):
                os.remove(filename)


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
