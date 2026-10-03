#!/usr/bin/env python3
"""Phase 1.5：TqSdk / Tushare 期货历史数据小样本验收（框架入口）。

只拉取配置中的短窗口与一段日度主力映射；不保存原始行情、不插值、不补造字段。
凭证只从环境变量读取，绝不打印。

数据源说明：
- TqSdk 适配器为自适应传输：优先 DataDownloader（专业版），账号无下载权限时
  自动降级为免费 get_kline_serial（同一交易所数据；2026-10-03 实测返回合约
  全历史）。传输方式记录在 tqsdk/transport 检查中。
- 无 Tushare 时：交易日历由天勤日线推导（tqsdk/{symbol}/calendar），窗口合约
  使用配置中经成交量实测确认的时期主力（window_contracts），换月由相邻合约
  日线 close_oi 交叉检测（tqsdk/{symbol}/rollover）；双源比较保持 BLOCKED。

退出码：0 = 全部 PASS；1 = 存在 FAIL；2 = 存在 BLOCKED（缺凭证/缺依赖/无法验证）。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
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
from acceptance.validation import ValidationEngine, detect_crossover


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


def check_rollover_continuity(tq: DataAdapter, engine: ValidationEngine,
                              product: dict[str, Any], cross: date,
                              cfg: dict[str, Any],
                              calendars: dict[str, set[date]],
                              results: CheckList,
                              fetched: dict[str, int]) -> None:
    """换月点连续合约不断裂：取切换日前后各 N 天的 KQ 连续合约 30 分钟线做全套校验。"""
    symbol = product["symbol"]
    days = cfg.get("rollover_continuity_days", 4)
    start = datetime(cross.year, cross.month, cross.day) - timedelta(days=days)
    end = (datetime(cross.year, cross.month, cross.day)
           + timedelta(days=days, hours=23, minutes=59, seconds=59))
    kq = product["tq_continuous"]
    try:
        rows = tq.fetch_bars(kq, start, end)
    except Exception as exc:  # noqa: BLE001 —— 取数异常必须可见
        results.append(CheckResult(
            f"tqsdk/{symbol}/rollover_continuity", Category.CONNECT, Status.FAIL,
            Severity.CRITICAL, f"{type(exc).__name__}: {exc}",
            {"rollover_date": cross.isoformat()}))
        return
    bars = normalize_bars("tqsdk", rows, kq)
    calendar = calendars.get(symbol, set())
    annotate_trade_dates(bars, calendar, engine.night_start)
    fetched["tqsdk"] += len(bars)
    results.extend(engine.validate_bars("tqsdk", symbol, "rollover_continuity", bars))
    results.extend(engine.validate_night_assignment("tqsdk", symbol, bars, calendar))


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

    # ---- 交易日历与主力映射（Tushare 优先）----
    calendars: dict[str, set[date]] = {}
    mappings: dict[str, list[dict[str, str]]] = {}
    ts = adapters.get("tushare")
    if ts is not None:
        cal_range = cfg.get("calendar_range", {"start": "2024-01-01", "end": "2024-10-20"})
        cal_start = date.fromisoformat(cal_range["start"])
        cal_end = date.fromisoformat(cal_range["end"])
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

    # ---- 天勤衍生：交易日历（日线并集）+ 日线 OI（换月检测用）----
    tq = adapters.get("tqsdk")
    daily_oi: dict[str, dict[str, dict[date, float | None]]] = {}
    if tq is not None and hasattr(tq, "fetch_daily"):
        cal_range = cfg.get("calendar_range", {"start": "2024-01-01", "end": "2024-10-20"})
        cal_start = date.fromisoformat(cal_range["start"])
        cal_end = date.fromisoformat(cal_range["end"])
        for product in cfg["products"]:
            symbol = product["symbol"]
            if calendars.get(symbol):
                continue  # Tushare 日历优先
            contracts = cfg.get("calendar_contracts", {}).get(symbol, [])
            days: set[date] = set()
            oi_by_contract: dict[str, dict[date, float | None]] = {}
            ok = True
            for contract in contracts:
                try:
                    rows = tq.fetch_daily(contract, cal_start, cal_end)
                except Exception as exc:  # noqa: BLE001 —— 取数异常必须可见
                    results.append(CheckResult(
                        f"tqsdk/{symbol}/calendar", Category.CALENDAR, Status.FAIL,
                        Severity.CRITICAL, f"{type(exc).__name__}: {exc}",
                        {"contract": contract}))
                    ok = False
                    break
                oi_by_contract[contract] = {r["date"]: r["close_oi"] for r in rows}
                days.update(r["date"] for r in rows)
            if not ok:
                continue
            calendars[symbol] = days
            daily_oi[symbol] = oi_by_contract
            results.append(CheckResult(
                f"tqsdk/{symbol}/calendar", Category.CALENDAR,
                Status.PASS if len(days) >= 150 else Status.FAIL,
                Severity.CRITICAL,
                f"{len(days)} trading days derived from TqSdk daily bars "
                f"({cal_range['start']}~{cal_range['end']}); no Tushare fut_trade_cal",
                {"trading_days": len(days), "contracts": contracts}))

    # ---- 换月检测（天勤日线 close_oi 交叉；无 Tushare 映射时的替代）----
    fetched = {"tqsdk": 0, "tushare": 0}
    if tq is not None and cfg.get("rollover_pairs"):
        win = cfg["rollover_mapping_window"]
        w0 = datetime.strptime(win["start_date"], "%Y%m%d").date()
        w1 = datetime.strptime(win["end_date"], "%Y%m%d").date()
        for product in cfg["products"]:
            symbol = product["symbol"]
            pair = cfg["rollover_pairs"].get(symbol)
            if not pair or symbol not in daily_oi:
                results.append(CheckResult(
                    f"tqsdk/{symbol}/rollover", Category.MAPPING, Status.BLOCKED,
                    Severity.IMPORTANT,
                    "no TqSdk daily OI data available for rollover detection",
                    {"product": symbol}))
                continue
            # 用完整序列检测（确认需要窗口外的后续交易日），再判断切换日是否落在窗口内
            old_oi = daily_oi[symbol].get(pair["old"], {})
            new_oi = daily_oi[symbol].get(pair["new"], {})
            cross = detect_crossover(old_oi, new_oi)
            if cross is not None and w0 <= cross <= w1:
                results.append(CheckResult(
                    f"tqsdk/{symbol}/rollover", Category.MAPPING, Status.PASS,
                    Severity.IMPORTANT,
                    f"rollover detected: {pair['old']} -> {pair['new']} on {cross} "
                    f"(daily close_oi crossover, TqSdk; no Tushare fut_mapping)",
                    {"rollover_date": cross.isoformat(),
                     "old": pair["old"], "new": pair["new"]}))
                check_rollover_continuity(tq, engine, product, cross, cfg,
                                          calendars, results, fetched)
            else:
                results.append(CheckResult(
                    f"tqsdk/{symbol}/rollover", Category.MAPPING, Status.PASS,
                    Severity.IMPORTANT,
                    f"no contract switch inside {win['start_date']}-{win['end_date']} "
                    f"({pair['old']} vs {pair['new']}); continuity check skipped",
                    {"old": pair["old"], "new": pair["new"]}))

    # ---- 逐窗口验收 ----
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
            # 合约解析优先级：Tushare 映射 > 配置中实测确认的时期主力 > 连续合约兜底
            explicit = (cfg.get("window_contracts", {}).get(wid, {}) or {}).get(symbol)
            tq_contract: str | None = None
            if actual:
                tq_contract = source_contract_to_tq(actual)
            elif explicit and "tqsdk" in adapters:
                tq_contract = explicit
                results.append(CheckResult(
                    f"tqsdk/{symbol}/{wid}/contract", Category.MAPPING, Status.PASS,
                    Severity.MINOR,
                    f"no Tushare mapping; using volume-verified actual contract "
                    f"{explicit} (window_contracts); not a stitched continuous series",
                    {"window": wid, "trade_day": trade_day, "contract": explicit}))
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

    # ---- 传输方式说明 ----
    if tq is not None:
        transport = getattr(tq, "transport", "pro")
        if transport == "free":
            results.append(CheckResult(
                "tqsdk/transport", Category.CONNECT, Status.PASS, Severity.MINOR,
                "pro DataDownloader not permitted for this account; all TqSdk bars "
                "fetched via free get_kline_serial (same exchange feed, full "
                "contract history, filtered to window)",
                {"transport": "free"}))
        else:
            results.append(CheckResult(
                "tqsdk/transport", Category.CONNECT, Status.PASS, Severity.MINOR,
                "DataDownloader (pro) transport",
                {"transport": "pro"}))

    for adapter in adapters.values():
        close = getattr(adapter, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass

    render_report(Path(args.report), cfg, results, mappings, comparisons, fetched)

    if results.has(Status.FAIL):
        return 1
    if results.has(Status.BLOCKED):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
