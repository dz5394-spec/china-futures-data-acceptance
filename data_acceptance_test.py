#!/usr/bin/env python3
"""Phase 1.5: small-sample acceptance of TqSdk and Tushare futures data.

This script deliberately requests only the configured intraday windows and one
short daily mapping window.  It never fills, interpolates, or writes raw market
data.  Credentials are read only from environment variables and never printed.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from datetime import datetime, date, time, timedelta
from pathlib import Path
from typing import Any, Iterable


REQUIRED_FIELDS = ("datetime", "open", "high", "low", "close", "volume", "open_oi", "close_oi")
COMMON_FIELDS = ("open", "high", "low", "close", "volume", "close_oi")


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


def source_contract_to_tq(ts_code: str) -> str:
    """Convert e.g. RB2410.SHF to TqSdk's SHFE.rb2410 form."""
    code, suffix = ts_code.split(".", 1)
    exchange = {"SHF": "SHFE", "DCE": "DCE", "CZC": "CZCE", "CFX": "CFFEX", "INE": "INE", "GFE": "GFEX"}.get(suffix.upper(), suffix.upper())
    return f"{exchange}.{code.lower()}"


def load_config(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        config = json.load(handle)
    if config.get("frequency_seconds") != 1800:
        raise ValueError("Phase 1.5 only accepts 1800-second (30 minute) bars")
    return config


class Results:
    def __init__(self) -> None:
        self.checks: list[dict[str, str]] = []
        self.notes: list[str] = []

    def add(self, name: str, status: str, detail: str) -> None:
        self.checks.append({"name": name, "status": status, "detail": detail})

    def has(self, status: str) -> bool:
        return any(check["status"] == status for check in self.checks)


def get_env(*names: str) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


def tq_fetch(symbol: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
    """Download one bounded 30-minute sample to a temporary CSV, then delete it."""
    try:
        import pandas as pd
        from tqsdk import TqApi, TqAuth
        from tqsdk.tools import DataDownloader
    except ImportError as exc:
        raise RuntimeError(f"TqSdk prerequisite missing: {exc.name}") from exc
    user = get_env("TQ_USER", "TQSDK_USER")
    password = get_env("TQ_PASSWORD", "TQSDK_PASSWORD")
    if not user or not password:
        raise RuntimeError("TqSdk credentials missing: set TQ_USER/TQ_PASSWORD (or TQSDK_USER/TQSDK_PASSWORD)")
    fd, filename = tempfile.mkstemp(prefix="phase15_tq_", suffix=".csv")
    os.close(fd)
    try:
        with TqApi(auth=TqAuth(user, password)) as api:
            task = DataDownloader(api, symbol, 1800, start, end, filename)
            while not task.is_finished():
                api.wait_update()
        frame = pd.read_csv(filename)
        return frame.to_dict("records")
    finally:
        if os.path.exists(filename):
            os.remove(filename)


def tushare_client() -> Any:
    try:
        import tushare as ts
    except ImportError as exc:
        raise RuntimeError(f"Tushare prerequisite missing: {exc.name}") from exc
    token = get_env("TUSHARE_TOKEN")
    if not token:
        raise RuntimeError("Tushare credential missing: set TUSHARE_TOKEN")
    return ts.pro_api(token)


def tushare_fetch(client: Any, contract: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
    frame = client.ft_mins(ts_code=contract, freq="30min", start_date=start.strftime("%Y-%m-%d %H:%M:%S"), end_date=end.strftime("%Y-%m-%d %H:%M:%S"))
    return frame.to_dict("records")


def tushare_calendar(client: Any, exchange: str, start: date, end: date) -> set[date]:
    frame = client.fut_trade_cal(exchange=exchange, start_date=start.strftime("%Y%m%d"), end_date=end.strftime("%Y%m%d"), is_open=1)
    return {datetime.strptime(str(row["cal_date"]), "%Y%m%d").date() for row in frame.to_dict("records") if int(row.get("is_open", 0)) == 1}


def tushare_mapping(client: Any, continuous: str, start_date: str, end_date: str) -> list[dict[str, str]]:
    frame = client.fut_mapping(ts_code=continuous, start_date=start_date, end_date=end_date)
    rows = []
    for row in frame.to_dict("records"):
        rows.append({"trade_date": str(row["trade_date"]), "continuous_symbol": str(row["ts_code"]), "actual_contract": str(row["mapping_ts_code"])})
    return sorted(rows, key=lambda row: row["trade_date"])


def tq_datetime(value: Any) -> datetime:
    # TqSdk CSV records use epoch nanoseconds; convert explicitly to Shanghai wall time.
    numeric = int(float(value))
    return datetime.utcfromtimestamp(numeric / 1_000_000_000) + timedelta(hours=8)


def normalize(source: str, rows: Iterable[dict[str, Any]], contract: str) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for row in rows:
        if source == "tqsdk":
            timestamp = tq_datetime(row.get("datetime"))
            open_oi, close_oi = row.get("open_oi"), row.get("close_oi")
            volume = row.get("volume")
        else:
            timestamp = parse_dt(str(row["trade_time"]))
            # ft_mins exposes only end-of-bar OI.  Do not infer open_oi.
            open_oi, close_oi, volume = None, row.get("oi"), row.get("vol")
        normalized.append({
            "contract": contract,
            "datetime": timestamp,
            "open": as_float(row.get("open")), "high": as_float(row.get("high")),
            "low": as_float(row.get("low")), "close": as_float(row.get("close")),
            "volume": as_float(volume), "open_oi": as_float(open_oi), "close_oi": as_float(close_oi),
        })
    return sorted(normalized, key=lambda row: row["datetime"])


def next_trade_day(day: date, trading_days: set[date]) -> date | None:
    candidate = day + timedelta(days=1)
    for _ in range(15):
        if candidate in trading_days:
            return candidate
        candidate += timedelta(days=1)
    return None


def annotate_trade_dates(rows: list[dict[str, Any]], trading_days: set[date], night_start: time) -> None:
    for row in rows:
        stamp = row["datetime"]
        calendar_day = stamp.date()
        if stamp.time() >= night_start:
            assigned = next_trade_day(calendar_day, trading_days)
        else:
            assigned = calendar_day
        row["bar_timestamp"] = stamp.strftime("%Y-%m-%d %H:%M:%S")
        row["calendar_date"] = calendar_day.isoformat()
        row["trade_date"] = assigned.isoformat() if assigned else None


def validate_bars(source: str, product: str, window: str, rows: list[dict[str, Any]], results: Results, cfg: dict[str, Any]) -> None:
    prefix = f"{source}/{product}/{window}"
    missing_fields = [field for field in REQUIRED_FIELDS if any(row.get(field) is None for row in rows)]
    if not rows:
        results.add(prefix + "/bars", "FAIL", "No 30-minute bars returned")
        return
    if missing_fields:
        results.add(prefix + "/fields", "FAIL", "Missing/null required fields: " + ", ".join(missing_fields))
    else:
        results.add(prefix + "/fields", "PASS", "All required 30-minute fields present")
    timestamps = [row["datetime"] for row in rows]
    duplicates = len(timestamps) - len(set(timestamps))
    results.add(prefix + "/duplicates", "PASS" if duplicates == 0 else "FAIL", f"duplicate bars={duplicates}")
    invalid = [row for row in rows if None in (row["open"], row["high"], row["low"], row["close"]) or min(row["open"], row["high"], row["low"], row["close"]) <= 0 or row["low"] > min(row["open"], row["close"]) or row["high"] < max(row["open"], row["close"])]
    results.add(prefix + "/ohlc", "PASS" if not invalid else "FAIL", f"invalid OHLC bars={len(invalid)}")
    suspicious_gaps = sum(1 for left, right in zip(timestamps, timestamps[1:]) if timedelta(minutes=30) < right - left < timedelta(minutes=90))
    results.add(prefix + "/gaps", "PASS" if suspicious_gaps == 0 else "FAIL", f"unexplained 30-90 minute gaps={suspicious_gaps}; longer exchange session breaks are not counted")
    oi_jumps = 0
    threshold = cfg["thresholds"]
    for left, right in zip(rows, rows[1:]):
        before, after = left["close_oi"], right["close_oi"]
        if before is not None and after is not None and abs(before) >= threshold["oi_jump_minimum_base"] and abs(after - before) / abs(before) > threshold["oi_jump_relative_threshold"]:
            oi_jumps += 1
    results.add(prefix + "/oi", "PASS" if oi_jumps == 0 else "WARN", f"suspected OI jumps={oi_jumps}; requires exchange/session review")
    minutes = {stamp.minute for stamp in timestamps}
    convention = "candidate start timestamp" if 0 in minutes else "not proven from this sample"
    results.add(prefix + "/timestamp", "PASS" if 0 in minutes else "WARN", convention)


def validate_night_rows(source: str, product: str, rows: list[dict[str, Any]], night_start: time, results: Results) -> None:
    night = [row for row in rows if row["datetime"].time() >= night_start]
    cross_midnight = [row for row in rows if row["datetime"].time() < time(8, 0)]
    bad_night = [row for row in night if row["trade_date"] is None or row["trade_date"] <= row["calendar_date"]]
    bad_cross = [row for row in cross_midnight if row["trade_date"] != row["calendar_date"]]
    results.add(f"{source}/{product}/night_trade_date", "PASS" if not bad_night else "FAIL", f"night bars={len(night)}, bad assignment={len(bad_night)}")
    if product == "AU":
        results.add(f"{source}/{product}/cross_midnight", "PASS" if cross_midnight and not bad_cross else "FAIL", f"cross-midnight bars={len(cross_midnight)}, bad assignment={len(bad_cross)}")


def mapping_contract(rows: list[dict[str, str]], trade_day: str) -> str | None:
    for row in rows:
        if row["trade_date"] == trade_day:
            return row["actual_contract"]
    return None


def rollover_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    changes = []
    for previous, current in zip(rows, rows[1:]):
        if previous["actual_contract"] != current["actual_contract"]:
            changes.extend((previous, current))
            break
    return changes


def compare_rows(tq: list[dict[str, Any]], ts: list[dict[str, Any]], cfg: dict[str, Any]) -> dict[str, int]:
    tq_by_time = {row["datetime"]: row for row in tq}
    ts_by_time = {row["datetime"]: row for row in ts}
    result = {"exact": 0, "minor": 0, "significant": 0, "missing": 0}
    for stamp in set(tq_by_time) | set(ts_by_time):
        left, right = tq_by_time.get(stamp), ts_by_time.get(stamp)
        if left is None or right is None:
            result["missing"] += 1
            continue
        classification = "exact"
        for field in COMMON_FIELDS:
            a, b = left[field], right[field]
            if a is None or b is None:
                classification = "significant"
                break
            if a == b:
                continue
            base = max(abs(a), abs(b), 1.0)
            relative = abs(a - b) / base
            limit = cfg["thresholds"]["minor_price_relative_difference"] if field in ("open", "high", "low", "close") else cfg["thresholds"]["minor_oi_relative_difference"] if field == "close_oi" else cfg["thresholds"]["minor_volume_relative_difference"]
            if relative <= limit and classification == "exact":
                classification = "minor"
            elif relative > limit:
                classification = "significant"
                break
        result[classification] += 1
    return result


def md_table(headers: list[str], rows: Iterable[Iterable[Any]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(value).replace("|", "\\|") for value in row) + " |")
    return lines


def render_report(path: Path, cfg: dict[str, Any], results: Results, mappings: dict[str, list[dict[str, str]]], rollovers: dict[str, list[dict[str, str]]], comparisons: dict[str, dict[str, int]], fetched: dict[str, int]) -> None:
    lines = ["# Phase 1.5 — 中国期货历史数据小样本验收报告", "", "## 数据源与方式", "", "- **TqSdk / 天勤**：`tqsdk.tools.DataDownloader`，1800 秒、临时 CSV；需专业版历史下载权限与天勤账户。", "- **Tushare Pro**：`fut_mapping`、`fut_trade_cal`、`ft_mins(freq=30min)`；分钟与映射接口可能要求独立权限/积分。", "- 本脚本只读取配置中的 5 个短窗口及 2024-01-02 至 2024-03-29 的日度主力映射；不保存原始行情、不插值。", "", "## 本次运行范围与实际取数", ""]
    lines += md_table(["来源", "标准化 bar 数", "说明"], [[source, count, "仅实际 API 返回的 bars" if count else "未取得数据"] for source, count in fetched.items()])
    lines += ["", "配置窗口：" + "; ".join(f"{item['id']} ({item['start']} ~ {item['end']})" for item in cfg["windows"]), "", "## 30分钟 bar、OI 与夜盘归属", "", "交易日字段规则：`bar_timestamp` 为供应商标准化后的上海时间；`calendar_date` 为其自然日；晚盘（>=20:00）归属下一实际交易日，跨午夜早盘归属其自然日。交易日由 Tushare `fut_trade_cal` 提供，未使用 `datetime` 日期直接替代交易日。", ""]
    lines += md_table(["检查", "状态", "结果"], [[check["name"], check["status"], check["detail"]] for check in results.checks])
    lines += ["", "## 换月验证", ""]
    for product in (item["symbol"] for item in cfg["products"]):
        lines.append(f"### {product}")
        rows = rollovers.get(product, [])
        if rows:
            lines += md_table(["trade_date", "continuous_symbol", "actual_contract"], [[row["trade_date"], row["continuous_symbol"], row["actual_contract"]] for row in rows])
        else:
            lines.append("未取得可验证的历史主力映射或窗口内未检测到切换；不能以当前主力合约回填。")
        lines.append("")
    lines += ["## 两源交叉验证", "", "比较键为同一实际月合约与标准化后的 30 分钟时间戳；比较 OHLC、volume、TqSdk `close_oi` 与 Tushare `oi`。Tushare 无原生 `open_oi`，未派生。", ""]
    lines += md_table(["样本", "完全相同", "微小差异", "明显差异", "缺失"], [[key, value["exact"], value["minor"], value["significant"], value["missing"]] for key, value in comparisons.items()] or [["无（至少一源未实际返回样本）", 0, 0, 0, 0]])
    lines += ["", "差异可能来自时间戳语义（bar 起点/终点）、供应商聚合规则、修订时点、会话划分或数据权限；本报告不自行认定原因。", "", "## 已发现问题", "", "- Tushare `ft_mins` 文档输出仅含 `oi`，不含原生 `open_oi`；因此其严格的 8 字段验收必然不完整，脚本不会用前一根 OI 补造。"]
    not_run = [check for check in results.checks if check["status"] == "NOT_RUN"]
    if not_run:
        lines += ["- " + check["detail"] for check in not_run]
    lines += ["", "## 尚未验证的问题", "", "- 只有在两源均成功取回配置样本后，才能判定具体合约、夜盘、长假边界和换月附近的实测结论。", "- 天勤连续主力与实际月合约的一致性需在两源都可用时，以 `fut_mapping` 指定的历史月合约逐根比对确认。", "", "## 适用性判断", "", "- **天勤作为主数据源**：" + ("本次样本通过后再作条件性结论。" if fetched.get("tqsdk") else "未实测，当前不能判定满足研究要求。"), "- **Tushare作为备用/校验源**：" + ("可用于本次已返回字段的交叉比较；原生 open_oi 缺失限制其作为完整 OI 校验源。" if fetched.get("tushare") else "未实测，当前不能判定满足交叉验证要求。"), ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/data_acceptance.json")
    parser.add_argument("--report", default="reports/data_acceptance_report.md")
    args = parser.parse_args()
    cfg, results = load_config(Path(args.config)), Results()
    night_start = datetime.strptime(cfg["night_session_start"], "%H:%M").time()
    mappings: dict[str, list[dict[str, str]]] = {}
    rollovers: dict[str, list[dict[str, str]]] = {}
    fetched = {"tqsdk": 0, "tushare": 0}
    comparisons: dict[str, dict[str, int]] = {}
    client = None
    try:
        client = tushare_client()
    except RuntimeError as exc:
        results.add("tushare/connect", "NOT_RUN", str(exc))
    calendars: dict[str, set[date]] = {}
    if client:
        calendar_start, calendar_end = date(2024, 1, 1), date(2024, 10, 20)
        for product in cfg["products"]:
            try:
                calendars[product["symbol"]] = tushare_calendar(client, product["exchange"], calendar_start, calendar_end)
                mappings[product["symbol"]] = tushare_mapping(client, product["tushare_continuous"], **cfg["rollover_mapping_window"])
                rollovers[product["symbol"]] = rollover_rows(mappings[product["symbol"]])
                results.add(f"tushare/{product['symbol']}/mapping", "PASS" if rollovers[product["symbol"]] else "FAIL", "historical mapping switch found" if rollovers[product["symbol"]] else "no switch in configured historical mapping window")
            except Exception as exc:  # API permission and endpoint errors must stay visible.
                results.add(f"tushare/{product['symbol']}/mapping", "FAIL", f"{type(exc).__name__}: {exc}")
    else:
        for product in cfg["products"]:
            results.add(f"tushare/{product['symbol']}/mapping", "NOT_RUN", "Cannot build historical actual-contract mapping without Tushare")
    tq_available = True
    try:
        import tqsdk  # noqa: F401
        if not (get_env("TQ_USER", "TQSDK_USER") and get_env("TQ_PASSWORD", "TQSDK_PASSWORD")):
            raise ImportError("TqSdk credential missing")
    except ImportError as exc:
        tq_available = False
        results.add("tqsdk/connect", "NOT_RUN", str(exc))
    for product in cfg["products"]:
        symbol, mapping = product["symbol"], mappings.get(product["symbol"], [])
        calendar = calendars.get(symbol, set())
        for window in cfg["windows"]:
            if symbol not in window["products"]:
                continue
            start, end = parse_dt(window["start"]), parse_dt(window["end"])
            trade_day = next_trade_day(start.date(), calendar).strftime("%Y%m%d") if start.time() >= night_start and calendar else start.strftime("%Y%m%d")
            actual = mapping_contract(mapping, trade_day)
            if not actual:
                results.add(f"sample/{symbol}/{window['id']}", "NOT_RUN", "No historical actual contract mapping for requested trade date")
                continue
            source_rows: dict[str, list[dict[str, Any]]] = {}
            if client:
                try:
                    source_rows["tushare"] = normalize("tushare", tushare_fetch(client, actual, start, end), actual)
                    annotate_trade_dates(source_rows["tushare"], calendar, night_start)
                    fetched["tushare"] += len(source_rows["tushare"])
                    validate_bars("tushare", symbol, window["id"], source_rows["tushare"], results, cfg)
                    validate_night_rows("tushare", symbol, source_rows["tushare"], night_start, results)
                except Exception as exc:
                    results.add(f"tushare/{symbol}/{window['id']}", "FAIL", f"{type(exc).__name__}: {exc}")
            if tq_available:
                try:
                    source_rows["tqsdk"] = normalize("tqsdk", tq_fetch(source_contract_to_tq(actual), start, end), actual)
                    annotate_trade_dates(source_rows["tqsdk"], calendar, night_start)
                    fetched["tqsdk"] += len(source_rows["tqsdk"])
                    validate_bars("tqsdk", symbol, window["id"], source_rows["tqsdk"], results, cfg)
                    validate_night_rows("tqsdk", symbol, source_rows["tqsdk"], night_start, results)
                except Exception as exc:
                    results.add(f"tqsdk/{symbol}/{window['id']}", "FAIL", f"{type(exc).__name__}: {exc}")
            if "tqsdk" in source_rows and "tushare" in source_rows:
                comparisons[f"{symbol}/{actual}/{window['id']}"] = compare_rows(source_rows["tqsdk"], source_rows["tushare"], cfg)
    render_report(Path(args.report), cfg, results, mappings, rollovers, comparisons, fetched)
    if results.has("FAIL"):
        return 1
    if results.has("NOT_RUN"):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
