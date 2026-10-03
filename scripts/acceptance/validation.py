"""验收引擎：对标准化 Bar 跑检查套件，产出统一 CheckResult。

诚实原则：
- 时间戳语义（bar 代表开盘还是收盘）无法从数据本身确认时，标 BLOCKED，不猜。
- 缺交易日历时，夜盘归属无法验证，标 BLOCKED。
- OI 缺失（如 Tushare 无原生 open_oi）如实标 FAIL（schema），不补造。
"""
from __future__ import annotations

from datetime import date, time, timedelta
from typing import Any

from .models import Bar, Category, CheckList, CheckResult, Severity, Status

REQUIRED_FIELDS = ("open", "high", "low", "close", "volume", "open_oi", "close_oi")
GRID_MINUTES = (0, 30)


def _field_value(bar: Bar, field: str) -> Any:
    return getattr(bar, field)


class ValidationEngine:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.thresholds = cfg.get("thresholds", {})
        night = cfg.get("night_session_start", "20:00")
        self.night_start = datetime_str_to_time(night)

    # ---- 单窗口 bar 校验 ----
    def validate_bars(self, source: str, product: str, window: str,
                      bars: list[Bar]) -> CheckList:
        prefix = f"{source}/{product}/{window}"
        out: CheckList = CheckList()

        if not bars:
            out.append(CheckResult(prefix + "/bars", Category.SCHEMA, Status.FAIL,
                                   Severity.CRITICAL, "No 30-minute bars returned",
                                   {"bar_count": 0}))
            return out

        missing = [f for f in REQUIRED_FIELDS
                   if any(_field_value(b, f) is None for b in bars)]
        if missing:
            out.append(CheckResult(prefix + "/fields", Category.SCHEMA, Status.FAIL,
                                   Severity.CRITICAL,
                                   "Missing/null required fields: " + ", ".join(missing),
                                   {"missing_fields": missing, "bar_count": len(bars)}))
        else:
            out.append(CheckResult(prefix + "/fields", Category.SCHEMA, Status.PASS,
                                   Severity.CRITICAL, "All required 30-minute fields present",
                                   {"bar_count": len(bars)}))

        stamps = [b.timestamp for b in bars]
        dups = len(stamps) - len(set(stamps))
        out.append(CheckResult(prefix + "/duplicates", Category.OHLC,
                               Status.PASS if dups == 0 else Status.FAIL,
                               Severity.IMPORTANT, f"duplicate bars={dups}",
                               {"duplicates": dups}))

        bad = [b for b in bars
               if None in (b.open, b.high, b.low, b.close)
               or min(b.open, b.high, b.low, b.close) <= 0
               or b.low > min(b.open, b.close)
               or b.high < max(b.open, b.close)]
        out.append(CheckResult(prefix + "/ohlc", Category.OHLC,
                               Status.PASS if not bad else Status.FAIL,
                               Severity.CRITICAL, f"invalid OHLC bars={len(bad)}",
                               {"invalid_count": len(bad)}))

        gaps = sum(1 for l, r in zip(stamps, stamps[1:])
                   if timedelta(minutes=30) < r - l < timedelta(minutes=90))
        out.append(CheckResult(prefix + "/gaps", Category.CALENDAR,
                               Status.PASS if gaps == 0 else Status.FAIL,
                               Severity.IMPORTANT,
                               f"unexplained 30-90 minute gaps={gaps}; "
                               "longer exchange session breaks are not counted",
                               {"suspicious_gaps": gaps}))

        out.append(self._timestamp_convention(prefix, stamps))
        out.append(self._oi_jumps(prefix, bars))
        return out

    def _timestamp_convention(self, prefix: str, stamps: list) -> CheckResult:
        minutes = {s.minute for s in stamps}
        if not minutes <= set(GRID_MINUTES):
            return CheckResult(prefix + "/timestamp", Category.TIME, Status.FAIL,
                               Severity.IMPORTANT,
                               f"bars not aligned to 30-minute grid: minutes={sorted(minutes)}",
                               {"minutes": sorted(minutes)})
        # 对齐到 :00/:30 网格，但"代表开盘还是收盘"无法从数据本身确认——不猜。
        return CheckResult(prefix + "/timestamp", Category.TIME, Status.BLOCKED,
                           Severity.IMPORTANT,
                           "bars align to :00/:30 grid, but bar-start vs bar-end semantics "
                           "cannot be confirmed from data alone; needs vendor doc or a "
                           "reference bar with known semantics",
                           {"minutes": sorted(minutes)})

    def _oi_jumps(self, prefix: str, bars: list[Bar]) -> CheckResult:
        jumps = 0
        base_min = self.thresholds.get("oi_jump_minimum_base", 100)
        ratio = self.thresholds.get("oi_jump_relative_threshold", 0.5)
        for left, right in zip(bars, bars[1:]):
            before, after = left.close_oi, right.close_oi
            if (before is not None and after is not None
                    and abs(before) >= base_min
                    and abs(after - before) / abs(before) > ratio):
                jumps += 1
        return CheckResult(prefix + "/oi_jumps", Category.OI,
                           Status.PASS if jumps == 0 else Status.FAIL,
                           Severity.IMPORTANT,
                           f"suspected OI jumps={jumps}; requires exchange/session review",
                           {"suspected_jumps": jumps})

    # ---- 夜盘交易日归属 ----
    def validate_night_assignment(self, source: str, product: str,
                                  bars: list[Bar],
                                  trading_days: set[date]) -> CheckList:
        prefix = f"{source}/{product}"
        out: CheckList = CheckList()
        if not trading_days:
            out.append(CheckResult(prefix + "/night_trade_date", Category.TIME,
                                   Status.BLOCKED, Severity.CRITICAL,
                                   "no trading calendar available; night-session "
                                   "trade_date assignment cannot be verified",
                                   {}))
            return out
        night = [b for b in bars if b.timestamp.time() >= self.night_start]
        bad_night = [b for b in night
                     if b.trade_date is None or b.trade_date <= b.calendar_date]
        out.append(CheckResult(
            prefix + "/night_trade_date", Category.TIME,
            Status.PASS if not bad_night else Status.FAIL, Severity.CRITICAL,
            f"night bars={len(night)}, bad assignment={len(bad_night)}; "
            "night session (>=20:00) must belong to the next trading day",
            {"night_bars": len(night), "bad": len(bad_night)}))
        if product == "AU":
            cross = [b for b in bars if b.timestamp.time() < time(8, 0)]
            bad_cross = [b for b in cross if b.trade_date != b.calendar_date]
            out.append(CheckResult(
                prefix + "/cross_midnight", Category.TIME,
                Status.PASS if cross and not bad_cross else
                (Status.BLOCKED if not cross else Status.FAIL),
                Severity.CRITICAL,
                f"cross-midnight bars={len(cross)}, bad assignment={len(bad_cross)}; "
                "post-midnight session belongs to its calendar date's trading day",
                {"cross_midnight_bars": len(cross), "bad": len(bad_cross)}))
        return out

    # ---- 主力映射 / 换月 ----
    def validate_mapping(self, product: str,
                         rows: list[dict[str, str]]) -> CheckList:
        prefix = f"mapping/{product}"
        out: CheckList = CheckList()
        if not rows:
            out.append(CheckResult(prefix + "/available", Category.MAPPING,
                                   Status.BLOCKED, Severity.IMPORTANT,
                                   "no historical mapping rows; rollover cannot be verified",
                                   {}))
            return out
        out.append(CheckResult(prefix + "/available", Category.MAPPING, Status.PASS,
                               Severity.IMPORTANT,
                               f"{len(rows)} historical mapping rows "
                               "(trade_date | continuous_symbol | actual_contract)",
                               {"row_count": len(rows)}))
        changes: list[dict[str, str]] = []
        for prev, cur in zip(rows, rows[1:]):
            if prev["actual_contract"] != cur["actual_contract"]:
                changes = [prev, cur]
                break
        if changes:
            out.append(CheckResult(
                prefix + "/rollover", Category.MAPPING, Status.PASS, Severity.IMPORTANT,
                f"rollover detected: {changes[0]['actual_contract']} -> "
                f"{changes[1]['actual_contract']} on {changes[1]['trade_date']}; "
                "mapping comes from historical fut_mapping, never backfilled "
                "with the current continuous contract",
                {"rollover": changes}))
        else:
            out.append(CheckResult(prefix + "/rollover", Category.MAPPING, Status.PASS,
                                   Severity.IMPORTANT,
                                   "no contract switch inside the configured mapping window",
                                   {}))
        return out


def datetime_str_to_time(value: str) -> time:
    from datetime import datetime as _dt
    return _dt.strptime(value, "%H:%M").time()


def detect_crossover(old_oi: dict[date, float | None],
                     new_oi: dict[date, float | None],
                     confirm_sessions: int = 3) -> date | None:
    """从相邻合约的日线 close_oi 序列检测主力切换日。

    返回新合约持仓量首次持续超过旧合约的交易日（需连续 confirm_sessions 个
    共同交易日确认，避免单日抖动误判）；无切换返回 None。
    """
    common = sorted(set(old_oi) & set(new_oi))
    for i, day in enumerate(common):
        window = common[i:i + confirm_sessions]
        if len(window) < confirm_sessions:
            break
        ok = True
        for day2 in window:
            old, new = old_oi[day2], new_oi[day2]
            if old is None or new is None or old <= 0 or not new > old:
                ok = False
                break
        if ok:
            return day
    return None
