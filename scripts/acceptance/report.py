"""验收报告渲染：markdown，区分"没发现问题"与"无法验证"。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .models import CheckList, Severity, Status


def _md_table(headers: list[str], rows) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(v).replace("|", "\\|") for v in row) + " |")
    return lines


def render_report(path: Path, cfg: dict[str, Any], results: CheckList,
                  mappings: dict[str, list[dict[str, str]]],
                  comparisons: dict[str, dict[str, int]],
                  fetched: dict[str, int]) -> None:
    lines = ["# Phase 1.5 — 中国期货历史数据小样本验收报告", ""]
    total = len(results)
    counts = results.count_by_status()
    crit = results.critical_failures()
    lines += ["## 汇总", "",
              f"- 检查总数：{total}；"
              f"PASS {counts['PASS']} / FAIL {counts['FAIL']} / "
              f"BLOCKED {counts['BLOCKED']}",
              f"- CRITICAL 级 FAIL：{len(crit)}",
              "",
              "> PASS = 测试没有发现问题；FAIL = 发现明确问题；"
              "BLOCKED = 因条件不足无法验证（缺凭证/缺依赖/缺日历/语义无法确认），"
              "不是\"没问题\"。",
              "",
              "## 数据源与方式", "",
              "- **TqSdk / 天勤**：自适应传输 —— 优先 `tqsdk.tools.DataDownloader`"
              "（专业版/试用；1800 秒、临时 CSV，读完即删）；账号无下载权限时自动降级"
              "为免费 `get_kline_serial`（同一交易所数据；实测返回合约全历史，按窗口过滤）。"
              "本次运行实际使用的传输方式见 `tqsdk/transport` 检查。",
              "- **Tushare Pro**：`fut_mapping`、`fut_trade_cal`、`ft_mins(freq=30min)`；"
              "分钟与映射接口可能要求独立权限/积分。",
              "- 本脚本只读取配置中的 5 个短窗口及 2024-01-02 至 2024-03-29 的日度主力映射；"
              "不保存原始行情、不插值。",
              "",
              "## 本次运行范围与实际取数", ""]
    lines += _md_table(["来源", "标准化 bar 数", "说明"],
                       [[s, c, "仅实际 API 返回的 bars" if c else "未取得数据"]
                        for s, c in fetched.items()])
    lines += ["",
              "配置窗口：" + "; ".join(
                  f"{w['id']} ({w['start']} ~ {w['end']})" for w in cfg["windows"]),
              "",
              "## 检查明细", ""]
    lines += _md_table(["检查", "类别", "状态", "严重度", "结果"],
                       [[r.check_name, r.category.value, r.status.value,
                         r.severity.value, r.message] for r in results])
    lines += ["", "## 换月验证", ""]
    for product in (p["symbol"] for p in cfg["products"]):
        lines.append(f"### {product}")
        rows = mappings.get(product, [])
        if rows:
            changes: list[dict[str, str]] = []
            for prev, cur in zip(rows, rows[1:]):
                if prev["actual_contract"] != cur["actual_contract"]:
                    changes = [prev, cur]
                    break
            if changes:
                lines += _md_table(["trade_date", "continuous_symbol", "actual_contract"],
                                   [[r["trade_date"], r["continuous_symbol"],
                                     r["actual_contract"]] for r in changes])
            else:
                lines.append("窗口内未检测到主力切换；映射来自历史 fut_mapping，未用当前主力回填。")
        else:
            lines.append("未取得可验证的历史主力映射；不能以当前主力合约回填。")
        lines.append("")
    lines += ["## 两源交叉验证", "",
              "比较键为同一实际月合约与标准化后的 30 分钟时间戳；比较 OHLC、volume、"
              "TqSdk `close_oi` 与 Tushare `oi`。Tushare 无原生 `open_oi`，未派生。",
              ""]
    lines += _md_table(["样本", "完全相同", "微小差异", "明显差异", "缺失"],
                       [[k, v["exact"], v["minor"], v["significant"], v["missing"]]
                        for k, v in comparisons.items()]
                       or [["无（至少一源未实际返回样本）", 0, 0, 0, 0]])
    lines += ["",
              "差异可能来自时间戳语义（bar 起点/终点）、供应商聚合规则、修订时点、"
              "会话划分或数据权限；本报告不自行认定原因。",
              "",
              "## 尚未验证的问题（BLOCKED 明细）", ""]
    blocked = [r for r in results if r.status == Status.BLOCKED]
    if blocked:
        lines += [f"- `{r.check_name}` [{r.severity.value}]：{r.message}" for r in blocked]
    else:
        lines.append("无。")
    lines += ["", "## 适用性判断", "",
              "- **天勤作为主数据源**："
              + ("本次样本通过后再作条件性结论。" if fetched.get("tqsdk")
                 else "未实测，当前不能判定满足研究要求。"),
              "- **Tushare作为备用/校验源**："
              + ("可用于本次已返回字段的交叉比较；原生 open_oi 缺失限制其作为完整 OI 校验源。"
                 if fetched.get("tushare") else "未实测，当前不能判定满足交叉验证要求。"),
              ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
