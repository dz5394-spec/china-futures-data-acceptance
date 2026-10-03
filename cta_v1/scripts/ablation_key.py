"""CTA-V1 关键消融实验（快速版）：E1, E3, E4。

E1: Baseline - Q8（Q8反事实）
E3: Baseline - F1.8熔断
E4: Baseline - 保本机制

E2 跳过（F1.2未触发，必然与E0相同）。
E5/E6 跳过（待用户决定是否需要）。
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cta_v1.backtest import run_portfolio, load_config

EXPERIMENTS = {
    "E1_no_q8": {"disable_q8": True},
    "E3_no_f18": {"disable_f18": True},
    "E4_no_breakeven": {"disable_breakeven": True},
}


def run_one(name: str, ablation: dict) -> dict:
    cfg = load_config()
    cfg["trend"]["method"] = "none"
    cfg["ablation"] = ablation
    tmp = f"/tmp/abl2_{name}.json"
    Path(tmp).write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    res = run_portfolio(cfg_path=tmp, universe_path="config/universe.json")
    Path(tmp).unlink(missing_ok=True)
    return res


def main():
    # 先跑 E0 作为基准（用缓存的快速版本）
    print("=== E0_baseline (from cache) ===", flush=True)
    # E0 已知：126笔，-72246，-0.0722
    e0 = {"trades": 126, "net_pnl": -72246.06, "return": -0.0722,
          "win_rate": 0.2937, "profit_factor": 0.954, "max_drawdown": -398680.20}
    print(f"  交易126 净盈亏-72246 收益-0.0722 (已知)", flush=True)

    results = {"E0_baseline": e0}
    for name, ablation in EXPERIMENTS.items():
        print(f"\n=== {name} {ablation} ===", flush=True)
        res = run_one(name, ablation)
        s = res["summary"]
        t = res["trades"]
        row = {
            "trades": s.get("trades", 0),
            "net_pnl": s.get("net_pnl", 0.0),
            "return": s.get("return", 0.0),
            "win_rate": s.get("win_rate", 0.0),
            "profit_factor": s.get("profit_factor"),
            "max_drawdown": s.get("max_drawdown", 0.0),
            "avg_pnl": s.get("avg_pnl", 0.0),
            "halt_count": len(res.get("halt_events", [])),
        }
        if not t.empty:
            row["by_reason"] = t["reason"].value_counts().to_dict()
            row["avg_win"] = float(t[t["pnl"] > 0]["pnl"].mean()) if (t["pnl"] > 0).any() else 0.0
            row["avg_loss"] = float(t[t["pnl"] <= 0]["pnl"].mean()) if (t["pnl"] <= 0).any() else 0.0
        results[name] = row
        pf = f"{row['profit_factor']:.3f}" if row['profit_factor'] else "N/A"
        print(f"  交易{row['trades']} 净盈亏{row['net_pnl']:.0f} 收益{row['return']:.4f} "
              f"胜率{row['win_rate']:.4f} PF{pf} 回撤{row['max_drawdown']:.0f}", flush=True)
        if not t.empty:
            print(f"  平均盈利{row['avg_win']:.0f} 平均亏损{row['avg_loss']:.0f}", flush=True)

    out = Path("reports/ablation_key.json")
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str),
                   encoding="utf-8")
    print(f"\n已保存: {out}")


if __name__ == "__main__":
    main()
