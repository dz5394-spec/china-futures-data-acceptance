"""R2-A 机制归因诊断分析脚本。
只做诊断，不修改任何策略规则。
输入: reports/r2a_E1_trades.csv, r2a_E2_trades.csv, r2a_E*_blocked.csv, r2a_E*_q9log.csv
输出: 诊断表格（stdout）+ reports/r2a_*.csv 中间数据
"""
import sys
from pathlib import Path
import pandas as pd
import numpy as np

RPT = Path("/home/hatch/workspace/cta-work/cta_v1/reports")

def load(name):
    t = pd.read_csv(RPT / f"r2a_{name}_trades.csv", parse_dates=["entry_time", "exit_time"])
    b = pd.read_csv(RPT / f"r2a_{name}_blocked.csv", parse_dates=["signal_time"])
    q9 = pd.read_csv(RPT / f"r2a_{name}_q9log.csv", parse_dates=["signal_time"])
    return t, b, q9

def cell_stats(df):
    """单个 cell 的统计。"""
    if len(df) == 0:
        return None
    wins = df[df["pnl"] > 0]
    gross_win = wins["pnl"].sum()
    gross_loss = -df[df["pnl"] <= 0]["pnl"].sum()
    pf = gross_win / gross_loss if gross_loss > 0 else np.nan
    hold_h = (df["exit_time"] - df["entry_time"]).dt.total_seconds() / 3600
    return {
        "trades": len(df),
        "pnl": df["pnl"].sum(),
        "win_rate": len(wins) / len(df),
        "pf": pf,
        "tp": (df["reason"] == "take_profit").sum(),
        "sl": (df["reason"] == "stop").sum(),
        "be": (df["reason"] == "breakeven").sum(),
        "avg_hold_h": hold_h.mean(),
    }

def print_table(title, df_grouped):
    print(f"\n{'='*70}")
    print(title)
    print(f"{'='*70}")
    print(f"{'cell':<35} {'n':>4} {'pnl':>10} {'wr':>6} {'pf':>6} "
          f"{'tp':>3} {'sl':>3} {'be':>3} {'hold_h':>7}")
    print("-" * 70)
    for key, s in sorted(df_grouped.items(), key=lambda x: x[1]["pnl"]):
        print(f"{str(key):<35} {s['trades']:>4} {s['pnl']:>10.0f} "
              f"{s['win_rate']:>6.1%} {s['pf']:>6.2f} "
              f"{s['tp']:>3} {s['sl']:>3} {s['be']:>3} {s['avg_hold_h']:>7.1f}")

def main():
    t1, b1, q9_1 = load("E1")
    t2, b2, q9_2 = load("E2")

    print(f"E1: {len(t1)}笔 PnL={t1['pnl'].sum():.0f} WR={(t1['pnl']>0).mean():.1%}")
    print(f"E2: {len(t2)}笔 PnL={t2['pnl'].sum():.0f} WR={(t2['pnl']>0).mean():.1%}")
    print(f"E1 blocked: {len(b1)}, E2 blocked: {len(b2)}")

    t2["dir"] = t2["direction"].map({1: "Long", -1: "Short"})

    # === 第一部分：Pattern × Direction × Regime ===
    pdr = {}
    for (pat, d, rg), g in t2.groupby(["pattern", "dir", "regime"]):
        s = cell_stats(g)
        if s:
            pdr[(pat, d, rg)] = s
    print_table("E2: Pattern × Direction × Regime（按PnL从差到好）", pdr)

    # === A. Short 亏损来源（按 pattern） ===
    short = t2[t2["dir"] == "Short"]
    sp = {}
    for pat, g in short.groupby("pattern"):
        s = cell_stats(g)
        if s:
            sp[pat] = s
    print_table("E2 Short 按 Pattern（PnL从差到好）", sp)
    print(f"\nE2 Short 总计: {len(short)}笔 PnL={short['pnl'].sum():.0f} "
          f"WR={(short['pnl']>0).mean():.1%}")

    # === B. Long 盈利来源（按 pattern） ===
    long = t2[t2["dir"] == "Long"]
    lp = {}
    for pat, g in long.groupby("pattern"):
        s = cell_stats(g)
        if s:
            lp[pat] = s
    print_table("E2 Long 按 Pattern（PnL从差到好）", lp)
    print(f"\nE2 Long 总计: {len(long)}笔 PnL={long['pnl'].sum():.0f} "
          f"WR={(long['pnl']>0).mean():.1%}")

    # Long 是否集中：按品种、按年
    print("\n--- E2 Long 按品种 ---")
    for p, g in long.groupby("product"):
        print(f"  {p}: {len(g)}笔 PnL={g['pnl'].sum():.0f}")
    long["year"] = long["entry_time"].dt.year
    print("--- E2 Long 按年 ---")
    for y, g in long.groupby("year"):
        print(f"  {y}: {len(g)}笔 PnL={g['pnl'].sum():.0f}")

    # === C. double_top 深挖 ===
    dt = t2[t2["pattern"] == "double_top"]
    print(f"\n{'='*70}")
    print(f"double_top 总计: {len(dt)}笔 PnL={dt['pnl'].sum():.0f}")
    print(f"{'='*70}")
    for (d, rg), g in dt.groupby(["dir", "regime"]):
        s = cell_stats(g)
        print(f"  double_top × {d} × {rg}: {s['trades']}笔 "
              f"PnL={s['pnl']:.0f} WR={s['win_rate']:.1%} PF={s['pf']:.2f}")

    # === D. triangle_desc 深挖 ===
    td = t2[t2["pattern"] == "triangle_desc"]
    print(f"\n{'='*70}")
    print(f"triangle_desc 总计: {len(td)}笔 PnL={td['pnl'].sum():.0f}")
    print(f"{'='*70}")
    for (d, rg), g in td.groupby(["dir", "regime"]):
        s = cell_stats(g)
        print(f"  triangle_desc × {d} × {rg}: {s['trades']}笔 "
              f"PnL={s['pnl']:.0f} WR={s['win_rate']:.1%} PF={s['pf']:.2f}")

    # === 第二部分：稳定性 ===
    print(f"\n{'='*70}")
    print("稳定性：Pattern × Year")
    print(f"{'='*70}")
    t2["year"] = t2["entry_time"].dt.year
    for (pat, y), g in t2.groupby(["pattern", "year"]):
        if len(g) >= 3:  # 小样本阈值
            print(f"  {pat} × {y}: {len(g)}笔 PnL={g['pnl'].sum():.0f} "
                  f"WR={(g['pnl']>0).mean():.1%}")
        else:
            print(f"  {pat} × {y}: {len(g)}笔 [小样本，仅作诊断]")

    print(f"\n{'='*70}")
    print("稳定性：Direction × Year")
    print(f"{'='*70}")
    for (d, y), g in t2.groupby(["dir", "year"]):
        print(f"  {d} × {y}: {len(g)}笔 PnL={g['pnl'].sum():.0f} "
              f"WR={(g['pnl']>0).mean():.1%}")

    print(f"\n{'='*70}")
    print("稳定性：Short 按品种（是否集中）")
    print(f"{'='*70}")
    for p, g in short.groupby("product"):
        print(f"  {p}: {len(g)}笔 PnL={g['pnl'].sum():.0f}")

    # === 第三部分：Q9 机会替换 ===
    print(f"\n{'='*70}")
    print("Q9 机会替换分析")
    print(f"{'='*70}")

    # Q9 过滤数量（严格证据）
    q9_filtered_e2 = q9_2[q9_2["filtered"] == True]
    print(f"\n[E2] Q9判定总数: {len(q9_2)}, 被过滤: {len(q9_filtered_e2)}")
    print("[E2] Q9被过滤信号的 pattern/direction/regime 分布:")
    # q9_log 没有 regime，需要从 blocked 合并
    b2_q9 = b2[b2["blocked_reason"] == "Q9过滤"]
    print(f"  blocked 中 Q9过滤: {len(b2_q9)}条")
    if len(b2_q9) > 0:
        print("  按 pattern:")
        for pat, g in b2_q9.groupby("pattern"):
            print(f"    {pat}: {len(g)}")
        print("  按 regime:")
        for rg, g in b2_q9.groupby("regime"):
            print(f"    {rg}: {len(g)}")

    # E1/E2 成交集合差异（严格证据）
    e1_ids = set(t1["signal_id"])
    e2_ids = set(t2["signal_id"])
    only_e1 = e1_ids - e2_ids
    only_e2 = e2_ids - e1_ids
    both = e1_ids & e2_ids
    print(f"\n[严格证据] E1成交: {len(e1_ids)}, E2成交: {len(e2_ids)}")
    print(f"[严格证据] 仅E1有: {len(only_e1)}, 仅E2有: {len(only_e2)}, 共有: {len(both)}")

    # E2 新增交易的 PnL
    t2_new = t2[t2["signal_id"].isin(only_e2)]
    print(f"[严格证据] E2新增交易: {len(t2_new)}笔 PnL={t2_new['pnl'].sum():.0f}")
    if len(t2_new) > 0:
        print("  新增交易按 pattern:")
        for pat, g in t2_new.groupby("pattern"):
            print(f"    {pat}: {len(g)}笔 PnL={g['pnl'].sum():.0f}")

    # E1 被 Q9 替代的候选：E1 中在 E2 里被 Q9 过滤的 signal
    # 注意：这是 portfolio-level 的比较，不是 trade-level 因果
    print(f"\n[推断边界] 无法严格证明某一笔E2交易是由某一笔被Q9过滤交易替代产生。")
    print(f"[推断边界] 以上为 portfolio-level opportunity substitution 证据。")

    # 保存中间数据
    pdr_df = pd.DataFrame([
        {"pattern": k[0], "direction": k[1], "regime": k[2], **v}
        for k, v in pdr.items()
    ])
    pdr_df.to_csv(RPT / "r2a_pattern_direction_regime.csv", index=False)
    print(f"\n已保存: r2a_pattern_direction_regime.csv")

if __name__ == "__main__":
    main()
