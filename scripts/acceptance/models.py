"""统一验收结果模型。

status 只有三种：
- PASS：检查通过（测试没有发现问题）
- FAIL：检查发现明确问题
- BLOCKED：因条件不足无法验证（缺凭证、缺依赖、缺日历、语义无法确认……）

BLOCKED 不是"没问题"，报告必须把"没发现问题"和"无法验证"区分开。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class Status(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    BLOCKED = "BLOCKED"


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    IMPORTANT = "IMPORTANT"
    MINOR = "MINOR"


class Category(str, Enum):
    CONNECT = "connect"      # 数据源连接 / 凭证 / 依赖
    SCHEMA = "schema"        # 字段存在性与类型
    OHLC = "ohlc"            # OHLC 数据质量
    TIME = "time"            # 时间语义：bar 起点/终点、时区、夜盘归属
    CALENDAR = "calendar"    # 交易日历与缺失 K 线
    OI = "oi"                # 持仓量验证
    MAPPING = "mapping"      # 真实合约 / 主力连续 / 连续合约区分与换月
    COMPARE = "compare"      # 双数据源比较


@dataclass
class Bar:
    """标准化后的 30 分钟 bar（与数据源无关）。"""
    contract: str
    timestamp: datetime          # 供应商时间戳标准化后的上海 wall time
    open: float | None
    high: float | None
    low: float | None
    close: float | None
    volume: float | None
    open_oi: float | None        # Tushare 无原生 open_oi 时为 None（不补造）
    close_oi: float | None
    bar_timestamp: str = ""      # "YYYY-MM-DD HH:MM:SS"
    calendar_date: str = ""      # 自然日 "YYYY-MM-DD"
    trade_date: str | None = None  # 归属交易日 "YYYY-MM-DD"


@dataclass
class CheckResult:
    check_name: str              # 如 "tqsdk/RB/normal_day/ohlc"
    category: Category
    status: Status
    severity: Severity
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)

    @property
    def is_pass(self) -> bool:
        return self.status == Status.PASS

    @property
    def is_fail(self) -> bool:
        return self.status == Status.FAIL

    @property
    def is_blocked(self) -> bool:
        return self.status == Status.BLOCKED


class CheckList(list):
    """CheckResult 列表的聚合辅助。"""

    def has(self, status: Status) -> bool:
        return any(r.status == status for r in self)

    def count_by_status(self) -> dict[str, int]:
        counts = {s.value: 0 for s in Status}
        for r in self:
            counts[r.status.value] += 1
        return counts

    def critical_failures(self) -> list[CheckResult]:
        return [r for r in self
                if r.status == Status.FAIL and r.severity == Severity.CRITICAL]
