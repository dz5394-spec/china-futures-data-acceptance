"""CTA-V1 模块消融实验 E0-E6。

E0: 完整Baseline
E1: Baseline - Q8
E2: Baseline - F1.2自动注资
E3: Baseline - F1.8熔断
E4: Baseline - 保本机制
E5: Baseline long-only
E6: Baseline short-only

所有实验使用完全相同的数据、形态、信号、执行和其他参数，只移除一个模块。
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cta_v1.backtest import run_portfolio, load_config

EXPERIMENTS = {
    "E0_baseline": {},
    "E1_no_q8": {"disable_q8": True},
    "E2_no_f12": {"disable_f12": True},
    "E3_no_f18": {"disable_f18": True},
    "E4_no_breakeven": {"disable_breakeven": True},
    "E5_long_only": {"long_only": True},
    "E6_short_only": {"short_only": True},
}


def run_one(name: str, ablation: dict) -> dict:
    cfg = load_config()
    cfg["trend"]["method"] = "none"  # Baseline
    if ablation:
        cfg["ablation"] = ablation
    tmp = f"/tmp/ablation_{name}.json"
    Path(tmp).write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    res = run_portfolio(cfg_path=tmp, universe_path="config/universe.json")
    Path(tmp).unlink(missing_ok=True)
    return res


def main():
    results = {}
    for name, ablation in EXPERIMENTS.items():
        print(f"\n=== {name} {ablation} ===", flush=True)
        res = run_one(name, ablation)
        s = res["summary"]
        # 确保所有 key 存在
        row = {
            "trades": s.get("trades", 0),
            "net_pnl": s.get("net_pnl", 0.0),
            "return": s.get("return", 0.0),
            "win_rate": s.get("win_rate", 0.0),
            "profit_factor": s.get("profit_factor"),
            "max_drawdown": s.get("max_drawdown", 0.0),
            "avg_pnl": s.get("avg_pnl", 0.0),
            "halt_count": len(res.get("halt_events", [])),
            "injection_count": len(res.get("injection_events", [])),
        }
        # 退出原因分布
        t = res["trades"]
        if not t.empty:
            row["by_reason"] = t["reason"].value_counts().to_dict()
            row["avg_win"] = float(t[t["pnl"] > 0]["pnl"].mean()) if (t["pnl"] > 0).any() else 0.0
            row["avg_loss"] = float(t[t["pnl"] <= 0]["pnl"].mean()) if (t["pnl"] <= 0).any() else 0.0
        else:
            row["by_reason"] = {}
            row["avg_win"] = 0.0
            row["avg_loss"] = 0.0
        results[name] = row
        print(f"  交易{s.get('trades',0)} 净盈亏{s.get('net_pnl',0):.0f} "
              f"收益{s.get('return',0):.4f} 胜率{s.get('win_rate',0):.4f} "
              f"PF{s.get('profit_factor')} 回撤{s.get('max_drawdown',0):.0f} "
              f"熔断{row['halt_count']} 注资{row['injection_count']}", flush=True)

    # 保存
    out = Path("reports/ablation_e0_e6.json")
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str),
                   encoding="utf-8")
    print(f"\n已保存: {out}")

    # 打印对比表
    print("\n" + "="*90)
    print(f"{'实验':<18} {'交易数':>6} {'净盈亏':>10} {'收益率':>8} {'胜率':>7} {'PF':>6} {'最大回撤':>10} {'熔断':>4} {'注资':>4}")
    print("-"*90)
    for name in EXPERIMENTS:
        r = results[name]
        pf = f"{r['profit_factor']:.3f}" if r['profit_factor'] else "N/A"
        print(f"{name:<18} {r['trades']:>6} {r['net_pnl']:>10.0f} "
              f"{r['return']:>8.4f} {r['win_rate']:>7.4f} {pf:>6} "
              f"{r['max_drawdown']:>10.0f} {r['halt_count']:>4} {r['injection_count']:>4}")
    print("="*90)


if __name__ == "__main__":
    main()
