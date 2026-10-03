"""双数据源比较：仅在相同实际合约、标准化时间戳下比较。

比较字段：OHLC、volume、TqSdk close_oi vs Tushare oi。
分档：exact（完全相同）/ minor（微小差异，阈值内）/ significant（明显差异）/ missing（某源缺失）。
时间戳对不齐的 bar 计入 missing，不强行对齐。
"""
from __future__ import annotations

from typing import Any

from .models import Bar, Category, CheckResult, Severity, Status

COMPARE_FIELDS = ("open", "high", "low", "close", "volume", "close_oi")


def _limit(field: str, thresholds: dict[str, Any]) -> float:
    if field in ("open", "high", "low", "close"):
        return thresholds.get("minor_price_relative_difference", 0.0001)
    if field == "close_oi":
        return thresholds.get("minor_oi_relative_difference", 0.01)
    return thresholds.get("minor_volume_relative_difference", 0.01)


def compare_bars(tq_bars: list[Bar], ts_bars: list[Bar],
                 thresholds: dict[str, Any]) -> dict[str, int]:
    tq_by_time = {b.timestamp: b for b in tq_bars}
    ts_by_time = {b.timestamp: b for b in ts_bars}
    result = {"exact": 0, "minor": 0, "significant": 0, "missing": 0}
    for stamp in set(tq_by_time) | set(ts_by_time):
        left, right = tq_by_time.get(stamp), ts_by_time.get(stamp)
        if left is None or right is None:
            result["missing"] += 1
            continue
        level = "exact"
        for f in COMPARE_FIELDS:
            a, b = getattr(left, f), getattr(right, f)
            if a is None or b is None:
                level = "significant"
                break
            if a == b:
                continue
            relative = abs(a - b) / max(abs(a), abs(b), 1.0)
            if relative <= _limit(f, thresholds):
                if level == "exact":
                    level = "minor"
            else:
                level = "significant"
                break
        result[level] += 1
    return result


def compare_check(sample: str, counts: dict[str, int]) -> CheckResult:
    total = sum(counts.values())
    if counts["significant"] or counts["missing"]:
        status, msg = Status.FAIL, (
            f"{counts['significant']} significant differences, "
            f"{counts['missing']} missing bars out of {total}")
    elif counts["minor"]:
        status, msg = Status.PASS, (
            f"{counts['exact']} exact, {counts['minor']} minor differences "
            f"(within thresholds) out of {total}")
    elif total:
        status, msg = Status.PASS, f"all {total} bars exactly match"
    else:
        status, msg = Status.BLOCKED, "no overlapping bars to compare"
    return CheckResult(f"compare/{sample}", Category.COMPARE, status,
                       Severity.IMPORTANT, msg, dict(counts, total=total))
