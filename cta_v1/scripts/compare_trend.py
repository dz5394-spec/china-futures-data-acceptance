"""趋势方案对比：method (none/er/adx/ma) × behavior (A/B/C)。

- none：无趋势过滤（基线）
- behavior: with_trend_only(A) / halt(B) / strict(C)
- 输出 reports/compare_trend.csv + compare_trend.json
- 数据走本地缓存（需先下载），无需凭证。
"""
import copy
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cta_v1.backtest import load_config, run_portfolio  # noqa: E402

METHODS = ["none", "kaufman_er", "adx", "ma"]
BEHAVIORS = ["with_trend_only", "halt", "strict"]
NAMES = {
    "none": "基线(无过滤)",
    "kaufman_er": "ER", "adx": "ADX", "ma": "MA",
    "with_trend_only": "A只做顺势", "halt": "B观望", "strict": "C加严",
}


def main() -> None:
    base = load_config()
    uni_path = Path(__file__).resolve().parents[1] / "config" / "universe.json"
    rows: list[dict] = []
    combos = [("none", "-")]
    combos += [(m, b) for m in METHODS[1:] for b in BEHAVIORS]
    for method, behavior in combos:
        cfg = copy.deepcopy(base)
        cfg["trend"]["method"] = method
        if behavior != "-":
            cfg["trend"]["behavior"] = behavior
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(cfg, f, ensure_ascii=False)
            tmp = f.name
        label = NAMES[method] if behavior == "-" else f"{NAMES[method]}+{NAMES[behavior]}"
        print(f"=== {label} ===", flush=True)
        try:
            res = run_portfolio(cfg_path=tmp, universe_path=str(uni_path))
        finally:
            Path(tmp).unlink(missing_ok=True)
        s = res["summary"]
        rows.append({
            "方案": label,
            "交易数": s.get("trades", 0),
            "净盈亏": s.get("net_pnl", 0),
            "收益率": s.get("return", 0),
            "胜率": s.get("win_rate", 0),
            "盈亏比": s.get("profit_factor", 0),
            "最大回撤": s.get("max_drawdown", 0),
            "熔断次数": len(res["halt_events"]),
        })
        print(json.dumps(s, ensure_ascii=False)[:200], flush=True)

    rep = Path(__file__).resolve().parents[1] / "reports"
    rep.mkdir(parents=True, exist_ok=True)
    import pandas as pd
    df = pd.DataFrame(rows)
    df.to_csv(rep / "compare_trend.csv", index=False, encoding="utf-8-sig")
    print("\n" + df.to_string(index=False))


if __name__ == "__main__":
    main()
