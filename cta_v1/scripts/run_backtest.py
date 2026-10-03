"""CTA-V1 回测入口：下载数据（本地缓存）→ 组合回测 → 报告。

凭证：TQ_USER / TQ_PASSWORD 环境变量传入（一次性，不写文件）。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cta_v1.backtest import run_portfolio  # noqa: E402


def main() -> None:
    res = run_portfolio()
    rep = Path(__file__).resolve().parents[1] / "reports"
    rep.mkdir(parents=True, exist_ok=True)
    res["trades"].to_csv(rep / "trades_v1.csv", index=False)
    res["equity"].to_csv(rep / "equity_v1.csv")
    summary = res["summary"]
    summary["halt_events"] = [
        {"time": str(e["time"]), "equity": round(e["equity"], 2),
         "peak": round(e["peak"], 2)} for e in res["halt_events"]
    ]
    (rep / "summary_v1.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
