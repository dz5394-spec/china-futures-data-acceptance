"""Q8 被过滤信号明细统计。"""
import sys
import json
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cta_v1.backtest import _prepare_product, load_config, load_universe


def main():
    cfg = load_config()
    cfg["trend"]["method"] = "none"
    uspec = load_universe("config/universe.json")
    for p, s in uspec.items():
        cfg["tq_continuous"][p] = s["tq"]
        cfg["contracts"][p] = {
            "multiplier": s["multiplier"], "tick": s["tick"],
            "margin_rate": s["margin_rate"], "commission": s["commission"],
        }

    q8_log = []
    for prod in uspec:
        _prepare_product(prod, cfg, {}, q8_log=q8_log)
        print(f"{prod}: 累计 {len(q8_log)}", flush=True)

    df = pd.DataFrame(q8_log)
    print(f"\n总 Q8 判定数: {len(df)}")
    print(f"被过滤数: {df['filtered'].sum()}")
    print(f"通过数: {(~df['filtered']).sum()}")

    # 分布统计
    filtered = df[df["filtered"]]
    print("\n=== need/margin 分布（被过滤的） ===")
    bins = [0, 0.11, 0.165, 0.22, 0.30, 10.0]
    labels = ["<11%", "11%~16.5%", "16.5%~22%", "22%~30%", ">30%"]
    filtered["bucket"] = pd.cut(filtered["need_margin_ratio"], bins=bins, labels=labels)
    print(filtered["bucket"].value_counts().to_string())

    print("\n=== 按方向 ===")
    print(filtered["side"].value_counts().to_string())

    print("\n=== 按品种 TOP10 ===")
    print(filtered["product"].value_counts().head(10).to_string())

    # 保存
    out = Path("reports/q8_filtered_details.csv")
    filtered.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"\n已保存: {out} ({len(filtered)} 行)")

    # 也保存全部（含通过的）供分析
    out2 = Path("reports/q8_all_details.csv")
    df.to_csv(out2, index=False, encoding="utf-8-sig")
    print(f"已保存: {out2} ({len(df)} 行)")


if __name__ == "__main__":
    main()
