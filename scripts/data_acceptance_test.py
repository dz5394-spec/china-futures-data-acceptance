#!/usr/bin/env python3
"""Phase 1.5：TqSdk / Tushare 期货历史数据小样本验收（框架入口）。

只拉取配置中的短窗口与一段日度主力映射；不保存原始行情、不插值、不补造字段。
凭证只从环境变量读取，绝不打印。

退出码：0 = 全部 PASS；1 = 存在 FAIL；2 = 存在 BLOCKED（缺凭证/缺依赖/无法验证）。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from acceptance.adapters import AdapterUnavailable, DataAdapter, build_adapter
from acceptance.compare import compare_bars, compare_check
from acceptance.models import Category, CheckList, CheckResult, Severity, Status
from acceptance.normalize import (annotate_trade_dates, next_trade_day,
                                  normalize_bars, parse_dt,
                                  source_contract_to_tq)
from acceptance.report import render_report
from acceptance.validation import ValidationEngine


def load_config(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        config = json.load(handle)
    if config.get("frequency_seconds") != 1800:
        raise ValueError("Phase 1.5 only accepts 1800-second (30 minute) bars")
    return config


def mapping_contract(rows: list[dict[str, str]], trade_day: str) -> str | None:
    for row in rows:
        if row["trade_date"] == trade_day:
            return row["actual_contract"]
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/data_acceptance.json")
    parser.add_argument("--report", default="reports/data_acceptance_report.md")
    args = parser.parse_args()

    cfg = load_config(Path(args.config))
    engine = ValidationEngine(cfg)
    results: CheckList = CheckList()
    night_start = engine.night_start

    # ---- 适配器 ----
    adapters: dict[str, DataAdapter] = {}
    for name in ("tqsdk", "tushare"):
        try:
            adapters[name] = build_adapter(name)
        except AdapterUnavailable as exc:
            results.append(CheckResult(
                f"{name}/connect", Category.CONNECT, Status.BLOCKED,
                Severity.CRITICAL, str(exc), {"adapter": name}))
        except Exception as exc:  # noqa: BLE001 —— 构造期异常必须可见
            results.append(CheckResult(
                f"{name}/connect", Category.CONNECT, Status.FAIL,
                Severity.CRITICAL, f"{type(exc).__name__}: {exc}",
                {"adapter": name}))

    # ---- 交易日历与主力映射（Tushare）----
    calendars: dict[str, set[date]] = {}
    mappings: dict[str, list[dict[str, str]]] = {}
    ts = adapters.get("tushare")
    if ts is not None:
        cal_start, cal_end = date(2024, 1, 1), date(2024, 10, 20)
        for product in cfg["products"]:
            symbol = product["symbol"]
            try:
                calendars[symbol] = ts.fetch_calendar(
                    product["exchange"], cal_start, cal_end)
                rows = ts.fetch_mapping(
                    product["tushare_continuous"], **cfg["rollover_mapping_window"])
                mappings[symbol] = rows
            except Exception as exc:  # noqa: BLE001 —— API 权限/端点错误必须可见
                results.append(CheckResult(
                    f"tushare/{symbol}/mapping", Category.MAPPING, Status.FAIL,
                    Severity.IMPORTANT, f"{type(exc).__name__}: {exc}",
                    {"product": symbol}))
                continue
            results.extend(engine.validate_mapping(symbol, rows))
    else:
        for product in cfg["products"]:
            results.append(CheckResult(
                f"tushare/{product['symbol']}/mapping", Category.MAPPING,
                Status.BLOCKED, Severity.IMPORTANT,
                "Cannot build historical actual-contract mapping without Tushare",
                {"product": product["symbol"]}))

    # ---- 逐窗口验收 ----
    fetched = {"tqsdk": 0, "tushare": 0}
    comparisons: dict[str, dict[str, int]] = {}
    for product in cfg["products"]:
        symbol = product["symbol"]
        mapping = mappings.get(symbol, [])
        calendar = calendars.get(symbol, set())
        for window in cfg["windows"]:
            if symbol not in window["products"]:
                continue
            wid = window["id"]
            start, end = parse_dt(window["start"]), parse_dt(window["end"])
            if start.time() >= night_start and calendar:
                anchor = next_trade_day(start.date(), calendar)
                trade_day = anchor.strftime("%Y%m%d") if anchor else start.strftime("%Y%m%d")
            else:
                trade_day = start.strftime("%Y%m%d")
            actual = mapping_contract(mapping, trade_day)
            # 有限验收降级：无 Tushare 主力映射时，用 TqSdk 连续合约只验证
            # 字段/OHLC/OI/时间语义；换月映射与双源比较保持 BLOCKED。
            tq_contract: str | None = None
            if actual:
                tq_contract = source_contract_to_tq(actual)
            elif "tqsdk" in adapters:
                tq_contract = product["tq_continuous"]
                results.append(CheckResult(
                    f"sample/{symbol}/{wid}", Category.MAPPING, Status.BLOCKED,
                    Severity.IMPORTANT,
                    "No historical actual-contract mapping (Tushare unavailable); "
                    f"falling back to TqSdk continuous contract {tq_contract} for "
                    "field/OHLC/OI validation only. Rollover and dual-source "
                    "comparison stay BLOCKED.",
                    {"window": wid, "trade_day": trade_day,
                     "fallback_contract": tq_contract}))
            if actual is None and tq_contract is None:
                results.append(CheckResult(
                    f"sample/{symbol}/{wid}", Category.MAPPING, Status.BLOCKED,
                    Severity.IMPORTANT,
                    "No historical actual contract mapping for requested trade date",
                    {"window": wid, "trade_day": trade_day}))
                continue

            bars_by_source: dict[str, list] = {}
            for name, adapter in adapters.items():
                if name == "tqsdk":
                    contract = tq_contract
                    label = actual or tq_contract
                else:
                    if not actual:
                        continue
                    contract = actual
                    label = actual
                try:
                    rows = adapter.fetch_bars(contract, start, end)
                except Exception as exc:  # noqa: BLE001 —— 取数异常必须可见
                    results.append(CheckResult(
                        f"{name}/{symbol}/{wid}", Category.CONNECT, Status.FAIL,
                        Severity.CRITICAL, f"{type(exc).__name__}: {exc}",
                        {"window": wid}))
                    continue
                bars = normalize_bars(name, rows, label)
                annotate_trade_dates(bars, calendar, night_start)
                bars_by_source[name] = bars
                fetched[name] += len(bars)
                results.extend(engine.validate_bars(name, symbol, wid, bars))
                results.extend(
                    engine.validate_night_assignment(name, symbol, bars, calendar))

            if "tqsdk" in bars_by_source and "tushare" in bars_by_source:
                counts = compare_bars(bars_by_source["tqsdk"],
                                      bars_by_source["tushare"],
                                      cfg.get("thresholds", {}))
                key = f"{symbol}/{actual}/{wid}"
                comparisons[key] = counts
                results.append(compare_check(key, counts))

    render_report(Path(args.report), cfg, results, mappings, comparisons, fetched)

    if results.has(Status.FAIL):
        return 1
    if results.has(Status.BLOCKED):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
