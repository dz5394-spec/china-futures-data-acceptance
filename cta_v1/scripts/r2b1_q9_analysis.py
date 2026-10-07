"""R2-B1: Q9 过滤质量研究 - Signal-level counterfactual 分析。

对每个被 Q9 过滤的信号，独立模拟如果通过 Q9 后的理论结果。
复用冻结的执行/SL/TP/BE 规则（portfolio.py 的 Position 类）。
不改变任何生产策略规则，只做研究。

输入:
  reports/r2a_E2_q9log.csv (Q9 判定日志)
  reports/r2a_E2_blocked.csv (被过滤信号，含 regime)
输出:
  reports/r2b1_q9_filter_quality.csv (每个信号的 counterfactual 结果)
"""
import sys
from pathlib import Path
from datetime import datetime
import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from cta_v1.backtest import load_config
from cta_v1.tq import load_bars
from cta_v1.portfolio import Position, position_lots, trade_levels, commission

RPT = Path("/home/hatch/workspace/cta-work/cta_v1/reports")
CFG = load_config("/home/hatch/workspace/cta-work/cta_v1/config/strategy_v1.json")


def simulate_counterfactual(product, direction, signal_time, contracts, risk,
                            bars_df, slip):
    """模拟单个信号的 counterfactual。返回 dict 或 None（无法可靠计算时）。
    
    严格复用冻结规则：
    - 入场：信号 bar 的下一根 30min bar 开盘 ± slippage
    - SL/TP/BE：trade_levels 计算（比例制）
    - 逐 bar 用 Position.update() 判定退出
    """
    # 找到信号 bar 的索引
    sig_ts = pd.Timestamp(signal_time)
    # bars_df 按 datetime 排序
    idx = bars_df.index[bars_df["datetime"] == sig_ts]
    if len(idx) == 0:
        return None
    i = idx[0]
    # 入场 bar 是下一根
    if i + 1 >= len(bars_df):
        return None  # 没有下一根 bar，无法计算
    entry_bar = bars_df.iloc[i + 1]
    entry_px = float(entry_bar["open"]) + (slip if direction == 1 else -slip)
    
    lots = position_lots(product, entry_px, contracts)
    if lots <= 0:
        return None  # 保证金不足1手，无法计算
    
    lv = trade_levels(direction, entry_px, lots, product, contracts, risk)
    pos = Position(product, direction, entry_px, lots, lv)
    
    # 逐 bar 模拟，记录 MAE/MFE
    mae = 0.0  # 最大不利偏移（负值）
    mfe = 0.0  # 最大有利偏移（正值）
    per_point = lots * contracts[product]["multiplier"]
    exit_info = None
    exit_time = None
    n_bars = 0
    
    for j in range(i + 1, len(bars_df)):
        bar = bars_df.iloc[j]
        n_bars += 1
        # 更新 MAE/MFE（用收盘价计算浮动盈亏）
        c = float(bar["close"])
        floating = direction * (c - entry_px) * per_point
        mae = min(mae, floating)
        mfe = max(mfe, floating)
        # 检查退出
        out = pos.update({"high": float(bar["high"]), "low": float(bar["low"])},
                         slippage=slip)
        if out is not None:
            exit_info = out
            exit_time = bar["datetime"]
            break
        # 安全上限：最多模拟 500 根 bar（约 3 个月），防止无限循环
        if n_bars > 500:
            break
    
    if exit_info is None:
        # 500 根内未退出，标记为无法可靠计算（不断言结果）
        return {
            "counterfactual_reliable": False,
            "unreliable_reason": "no_exit_within_500_bars",
        }
    
    # 计算 PnL（扣手续费）
    pnl_gross = pos.pnl(exit_info["price"], contracts)
    fee = 2 * commission(product, lots, entry_px, contracts)
    net = pnl_gross - fee
    
    hold_hours = (pd.Timestamp(exit_time) - sig_ts).total_seconds() / 3600
    
    return {
        "counterfactual_reliable": True,
        "counterfactual_entry": entry_px,
        "counterfactual_exit": exit_info["price"],
        "counterfactual_exit_reason": exit_info["reason"],
        "counterfactual_pnl": net,
        "mae": mae,
        "mfe": mfe,
        "holding_hours": hold_hours,
        "lots": lots,
    }


def main():
    print("加载 Q9 日志...", flush=True)
    q9 = pd.read_csv(RPT / "r2a_E2_q9log.csv", parse_dates=["signal_time"])
    # 只取被过滤的
    q9f = q9[q9["filtered"] == True].copy()
    print(f"Q9 过滤信号总数: {len(q9f)}", flush=True)
    
    print("加载 blocked 数据（regime）...", flush=True)
    blocked = pd.read_csv(RPT / "r2a_E2_blocked.csv", parse_dates=["signal_time"])
    bq9 = blocked[blocked["blocked_reason"] == "Q9过滤"][["signal_id", "regime"]].copy()
    
    # 合并 regime
    # q9log 没有 signal_id，需要构造
    q9f["signal_id"] = q9f["product"] + "_" + q9f["signal_time"].dt.strftime("%Y%m%d_%H%M")
    q9f = q9f.merge(bq9, on="signal_id", how="left")
    print(f"合并 regime 后: {len(q9f)}, 缺失 regime: {q9f['regime'].isna().sum()}", flush=True)
    
    # R2-B1 修复：从 universe.json 加载完整合约规格（同 run_portfolio）
    import json
    from cta_v1.backtest import load_universe
    uspec = load_universe("/home/hatch/workspace/cta-work/cta_v1/config/universe.json")
    contracts = {}
    tq_map = {}
    sectors = {}
    for p, s in uspec.items():
        contracts[p] = {
            "multiplier": s["multiplier"], "tick": s["tick"],
            "margin_rate": s["margin_rate"], "commission": s["commission"],
        }
        tq_map[p] = s["tq"]
        sectors[p] = s["sector"]
    print(f"加载合约规格: {len(contracts)} 个品种", flush=True)
    
    risk = CFG["risk"]
    slip_map = {p: contracts[p]["tick"] * CFG["execution"]["slippage_ticks"]
                for p in contracts}
    
    # 按产品分组，批量加载 bars
    results = []
    bt = CFG["backtest"]
    start = datetime.fromisoformat(bt["data_start"])
    end = datetime.fromisoformat(bt["data_end"])
    
    for product, g in q9f.groupby("product"):
        print(f"处理 {product}: {len(g)} 个信号...", flush=True)
        if product not in contracts:
            print(f"  跳过 {product}（无合约规格）", flush=True)
            continue
        tq_symbol = tq_map.get(product)
        if not tq_symbol:
            print(f"  跳过 {product}（无 tq 合约）", flush=True)
            continue
        try:
            bars = load_bars(product, tq_symbol, start, end, 1800)
        except Exception as e:
            print(f"  加载 {product} bars 失败: {e}", flush=True)
            continue
        bars = bars.sort_values("datetime").reset_index(drop=True)
        slip = slip_map.get(product, 0)
        
        for _, row in g.iterrows():
            direction = 1 if row["side"] == "long" else -1
            sim = simulate_counterfactual(
                product, direction, row["signal_time"],
                contracts, risk, bars, slip)
            
            # 提取 pattern（去掉"形态:"前缀）
            pat = str(row["pattern"])
            if ":" in pat:
                pat = pat.split(":", 1)[1]
            
            # 区分整数关口 vs 其他
            barrier = str(row["barrier"])
            is_integer = "整数关口" in barrier
            
            rec = {
                "signal_id": row["signal_id"],
                "instrument": product,
                "timestamp": row["signal_time"],
                "pattern": pat,
                "direction": row["side"],
                "regime": row["regime"],
                "q9_reason": barrier,
                "q9_obstacle_type": "integer_level_obstacle" if is_integer else "other_obstacle",
                "q9_target_price": row["target_price"],
                "entry_price_filter": row["entry_price"],  # Q9 过滤时用的价格
                "counterfactual": True,
            }
            if sim is None:
                rec.update({
                    "counterfactual_reliable": False,
                    "unreliable_reason": "no_data",
                })
            else:
                rec.update(sim)
            results.append(rec)
    
    df = pd.DataFrame(results)
    out_path = RPT / "r2b1_q9_filter_quality.csv"
    df.to_csv(out_path, index=False)
    print(f"\n完成！共 {len(df)} 条记录", flush=True)
    print(f"可靠计算: {(df['counterfactual_reliable']==True).sum()}", flush=True)
    print(f"不可靠: {(df['counterfactual_reliable']!=True).sum()}", flush=True)
    print(f"已保存: {out_path}", flush=True)


if __name__ == "__main__":
    main()
