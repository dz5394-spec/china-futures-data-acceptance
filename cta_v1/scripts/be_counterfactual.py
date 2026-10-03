"""E4 反事实归因：24笔BE退出的逐笔配对分析。

对E0中每笔 reason='breakeven' 的交易，找到E4（无保本）中相同 entry 的交易，
比较最终结局，计算 MFE/MAE，分类 A/B/C/D。
"""
import sys
import json
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cta_v1.backtest import run_portfolio, load_config, _prepare_product
from cta_v1.portfolio import trade_levels


def run_cfg(ablation: dict, tag: str):
    cfg = load_config()
    cfg["trend"]["method"] = "none"
    if ablation:
        cfg["ablation"] = ablation
    tmp = f"/tmp/be_{tag}.json"
    Path(tmp).write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    res = run_portfolio(cfg_path=tmp, universe_path="config/universe.json")
    Path(tmp).unlink(missing_ok=True)
    return res, cfg


def compute_mfe_mae(trade, cfg):
    """重放交易持仓期间的 bars，计算 MFE/MAE。"""
    prod = trade["product"]
    # 需要带 universe 的 cfg 来准备数据
    from cta_v1.backtest import load_universe
    uspec = load_universe("config/universe.json")
    cfg2 = dict(cfg)
    # _prepare_product 需要 cfg["tq_continuous"] 等，已在 run 中设置
    # 这里简化：直接用缓存的特征数据重放
    df = _prepare_product(prod, cfg, {})
    entry_t = pd.Timestamp(trade["entry_time"])
    exit_t = pd.Timestamp(trade["exit_time"])
    mask = (pd.to_datetime(df["datetime"]) > entry_t) & (pd.to_datetime(df["datetime"]) <= exit_t)
    bars = df[mask]
    if bars.empty:
        return 0.0, 0.0

    d = trade["direction"]
    entry = trade["entry"]
    lots = trade["lots"]
    # 获取合约规格
    contracts = cfg["contracts"]
    # 如果是 universe 模式，contracts 已被覆盖
    mult = contracts[prod]["multiplier"] if prod in contracts else 10

    mfe = 0.0  # 最大浮盈
    mae = 0.0  # 最大浮亏（负值）
    for _, bar in bars.iterrows():
        hi, lo = bar["high"], bar["low"]
        if d == 1:
            cur_mfe = (hi - entry) * lots * mult
            cur_mae = (lo - entry) * lots * mult
        else:
            cur_mfe = (entry - lo) * lots * mult
            cur_mae = (entry - hi) * lots * mult
        mfe = max(mfe, cur_mfe)
        mae = min(mae, cur_mae)
    return mfe, mae


def main():
    print("运行 E0（基线）...", flush=True)
    res0, cfg0 = run_cfg({}, "e0")
    print("运行 E4（无保本）...", flush=True)
    res4, cfg4 = run_cfg({"disable_breakeven": True}, "e4")

    t0 = res0["trades"]
    t4 = res4["trades"]

    be_trades = t0[t0["reason"] == "breakeven"].copy()
    print(f"\nE0 中 BE 退出: {len(be_trades)} 笔", flush=True)

    # 在 E4 中按 (product, entry_time, direction) 匹配
    # entry_time 在 E0 中记录的是 signal_time，需要小心
    # 用 product + direction + entry_price 匹配更可靠
    results = []
    for _, be in be_trades.iterrows():
        prod = be["product"]
        d = be["direction"]
        entry_px = be["entry"]
        # 在 E4 中找相同产品、方向、相近入场价的交易
        candidates = t4[(t4["product"] == prod) & (t4["direction"] == d)]
        # 入场价差异 < 1% 的认为是同一笔
        candidates = candidates[abs(candidates["entry"] - entry_px) / entry_px < 0.01]
        if candidates.empty:
            # 可能 E4 中这笔没成交（组合约束），标记
            match = None
        else:
            # 取时间最接近的
            be_time = pd.Timestamp(be["entry_time"])
            candidates = candidates.copy()
            candidates["time_diff"] = abs(pd.to_datetime(candidates["entry_time"]) - be_time)
            match = candidates.loc[candidates["time_diff"].idxmin()]

        # 计算 E0 这笔的 MFE/MAE（用 E0 的实际持仓期间）
        mfe0, mae0 = compute_mfe_mae(be, cfg0)

        rec = {
            "product": prod,
            "side": "long" if d == 1 else "short",
            "entry_time": str(be["entry_time"]),
            "entry_price": be["entry"],
            "lots": int(be["lots"]),
            "margin": float(be["margin"]),
            "be_exit_price": be["exit"],
            "be_pnl": float(be["pnl"]),
            "mfe": mfe0,
            "mae": mae0,
        }
        if match is not None:
            rec.update({
                "cf_exit_time": str(match["exit_time"]),
                "cf_exit_price": match["exit"],
                "cf_reason": match["reason"],
                "cf_pnl": float(match["pnl"]),
                "cf_mfe": None,  # 简化，不重算 E4 的 MFE
            })
            # 分类
            cf_pnl = match["pnl"]
            if match["reason"] == "take_profit":
                rec["class"] = "A"  # BE后本来应该止盈
            elif match["reason"] == "stop":
                rec["class"] = "B"  # BE后最终止损
            elif abs(cf_pnl) < abs(be["pnl"]):
                rec["class"] = "C"  # 小亏/小赚
            else:
                rec["class"] = "D"
        else:
            rec.update({
                "cf_exit_time": None, "cf_exit_price": None,
                "cf_reason": "NO_TRADE", "cf_pnl": None, "class": "D",
            })
        results.append(rec)

    # 汇总
    df = pd.DataFrame(results)
    print("\n" + "="*80)
    print("24笔BE反事实配对结果")
    print("="*80)
    print(f"\n分类统计:")
    print(df["class"].value_counts().to_string())

    matched = df[df["cf_pnl"].notna()]
    print(f"\n配对成功: {len(matched)}/{len(df)}")
    if not matched.empty:
        be_total = matched["be_pnl"].sum()
        cf_total = matched["cf_pnl"].sum()
        print(f"\nBE实际总PnL: {be_total:.0f}")
        print(f"关闭BE后反事实总PnL: {cf_total:.0f}")
        print(f"差额 (CF - BE): {cf_total - be_total:.0f}")
        print(f"\nBE避免的亏损 vs BE造成的机会成本:")
        # BE避免的：CF是更大亏损，BE是小亏
        avoided = matched[matched["cf_pnl"] < matched["be_pnl"]]
        # BE造成的：CF是盈利或更小亏损，BE是亏损
        opportunity = matched[matched["cf_pnl"] > matched["be_pnl"]]
        print(f"  BE避免潜在亏损的笔数: {len(avoided)}, 金额: {(matched['be_pnl'] - matched['cf_pnl'])[matched['cf_pnl'] < matched['be_pnl']].sum():.0f}")
        print(f"  BE造成机会成本的笔数: {len(opportunity)}, 金额: {(matched['cf_pnl'] - matched['be_pnl'])[matched['cf_pnl'] > matched['be_pnl']].sum():.0f}")

    # 保存明细
    out = Path("reports/be_counterfactual.csv")
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"\n明细已保存: {out}")

    # 打印每笔
    print("\n" + "-"*80)
    print("逐笔明细 (product, side, BE PnL → CF PnL, 分类):")
    for _, r in df.iterrows():
        cf = f"{r['cf_pnl']:.0f}({r['cf_reason']})" if r['cf_pnl'] is not None else "无配对"
        print(f"  {r['product']:>4} {r['side']:>5} {r['be_pnl']:>8.0f} → {cf:>20} [{r['class']}] MFE={r['mfe']:.0f} MAE={r['mae']:.0f}")


if __name__ == "__main__":
    main()
