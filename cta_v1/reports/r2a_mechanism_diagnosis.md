# R2-A 机制归因诊断报告

**实验**: E2（7形态 + Q8 + Q9，52品种，2023-01~2025-12）
**状态**: 诊断完成，策略规则未做任何修改
**日期**: 2026-10-07

---

## 1. Executive Summary

### 核心问题回答

**最大亏损来源是什么？**
**Confirmed**: `double_top × Short × mid` 是最大亏损单元：49笔，PnL -499,022，占 E2 总亏损（-709,179）的 70%，占 Short 总亏损（-1,030,477）的 48%。

**Short问题是否仍然存在？**
**Confirmed**: 是。E2 Short 94笔，PnL -1,030,477，胜率仅 11.7%，PF 0.35。Short 在 2023/2024/2025 三年持续亏损，且逐年恶化（-210k → -248k → -572k）。

**double_top问题是否仍然存在？**
**Confirmed**: 是，但有重要细节。double_top 总计 58笔（全部为 Short），PnL -631,535。但跨年份不稳定：2023年基本打平（18笔，-1,403），2024年（13笔，-204,938）和2025年（27笔，-425,194）大幅恶化。

**triangle_desc问题是否值得继续研究？**
**Strong indication**: 值得。triangle_desc 29笔（全部为 Short），PnL -269,037，胜率 13.8%。与 double_top 高度相似的亏损模式（Short × mid 为主），但样本量较小，需要更多数据验证。

**Q9到底表现出什么现象？**
**Confirmed**: Q9 是一个极重型的过滤器：
- 在 E2 中判定 8,287 个信号，过滤 7,820 个（94%）
- 其中 90%（7,084个）是因为"整数关口"阻碍
- E1→E2：223笔 → 153笔，过滤了70笔
- 但 E1/E2 成交集合重叠仅 8 笔，说明 5仓位限制导致极强的路径依赖
- E2 新增进入的 145 笔交易 PnL 为 -707,410（亏损）

---

## 2. Pattern × Direction × Regime 完整表格

E2 总计：153笔，PnL -709,179，胜率 22.9%

| Pattern | Direction | Regime | Trades | PnL | Win Rate | PF | TP | SL | BE | Avg Hold (h) | PnL 贡献占比 |
|---------|-----------|--------|--------|-----|----------|----|----|----|----|--------------|--------------|
| double_top | Short | mid | 49 | -499,022 | 14.3% | 0.37 | 7 | 32 | 10 | 138.3 | -70.4% |
| triangle_desc | Short | mid | 24 | -249,497 | 16.7% | 0.40 | 4 | 17 | 3 | 165.2 | -35.2% |
| double_top | Short | high | 9 | -132,514 | 0.0% | 0.00 | 0 | 7 | 2 | 102.9 | -18.7% |
| hs_top | Short | mid | 6 | -112,717 | 0.0% | 0.00 | 0 | 5 | 1 | 245.5 | -15.9% |
| triangle_asc | Long | mid | 3 | -31,353 | 0.0% | 0.00 | 0 | 1 | 2 | 89.8 | -4.4% |
| triangle_desc | Short | high | 5 | -19,540 | 0.0% | 0.00 | 0 | 1 | 4 | 152.8 | -2.8% |
| hs_top | Short | high | 1 | -17,187 | 0.0% | 0.00 | 0 | 1 | 0 | 80.0 | -2.4% |
| triangle_asc | Long | low | 1 | -4,240 | 0.0% | 0.00 | 0 | 0 | 1 | 115.0 | -0.6% |
| hs_bottom | Long | low | 1 | +40,759 | 100.0% | n/a | 1 | 0 | 0 | 27.0 | +5.7% |
| hs_bottom | Long | mid | 3 | +51,935 | 66.7% | 3.14 | 2 | 1 | 0 | 140.8 | +7.3% |
| double_bottom | Long | low | 5 | +76,972 | 60.0% | 2.59 | 3 | 2 | 0 | 63.4 | +10.9% |
| double_bottom | Long | mid | 46 | +187,225 | 39.1% | 1.34 | 18 | 23 | 5 | 187.7 | +26.4% |

**注**: PnL贡献占比 = cell PnL / E2总PnL(-709,179)。Short cells 为负贡献，Long cells 为正贡献。

### 关键观察

1. **亏损高度集中于 Short × mid**：前两个亏损单元（double_top×Short×mid 和 triangle_desc×Short×mid）合计 -748,519，占总亏损的 105%（被 Long 盈利部分抵消）。
2. **所有 Short cells 胜率都极低**：最高仅 16.7%（triangle_desc×Short×mid），有 4 个 cell 胜率为 0%。
3. **Long 盈利集中于 double_bottom**：51笔中的 46笔在 mid regime，贡献 +187,225。

---

## 3. Short 诊断

### 3.1 按 Pattern（PnL 从差到好）

| Pattern | Trades | PnL | Win Rate | PF |
|---------|--------|-----|----------|----|
| double_top | 58 | -631,535 | 12.1% | 0.32 |
| triangle_desc | 29 | -269,037 | 13.8% | 0.38 |
| hs_top | 7 | -129,904 | 0.0% | 0.00 |
| **总计** | **94** | **-1,030,477** | **11.7%** | **0.35** |

**Confirmed**: double_top 是 Short 亏损的最大来源（61%），triangle_desc 第二（26%），hs_top 第三（13%）。

### 3.2 按 Regime

- Short × mid：79笔（84%），PnL -861,236
- Short × high：15笔（16%），PnL -169,241
- Short × low：0笔

**Confirmed**: Short 亏损主要发生在 mid regime（84%）。

### 3.3 按 Instrument（是否集中）

| 品种 | Trades | PnL |
|------|--------|-----|
| AU | 29 | -298,792 |
| C | 23 | -208,813 |
| CS | 14 | -196,705 |
| HC | 11 | -42,838 |
| MA | 5 | -103,477 |
| RB | 5 | -34,292 |
| BU | 3 | -51,238 |
| 其他 | 4 | -93,322 |

**Strong indication**: Short 亏损分布在多个品种（AU、C、CS 为主），不是单一品种问题。但 AU（29笔，-299k）占比 29%，值得注意。

### 3.4 按 Year（是否持续）

| 年份 | Trades | PnL | Win Rate |
|------|--------|-----|----------|
| 2023 | 31 | -209,964 | 19.4% |
| 2024 | 18 | -248,164 | 11.1% |
| 2025 | 45 | -572,349 | 6.7% |

**Confirmed**: Short 在三年持续亏损，且逐年恶化。2025年亏损（-572k）超过前两年总和，胜率降至 6.7%。

---

## 4. Long 诊断

### 4.1 按 Pattern

| Pattern | Trades | PnL | Win Rate | PF |
|---------|--------|-----|----------|----|
| double_bottom | 51 | +264,197 | 41.2% | 1.44 |
| hs_bottom | 4 | +92,694 | 75.0% | 4.82 |
| triangle_asc | 4 | -35,593 | 0.0% | 0.00 |
| **总计** | **59** | **+321,298** | **40.7%** | **1.35** |

**Confirmed**: Long 盈利主要来自 double_bottom（82%）。

### 4.2 集中度检查

**按品种**：
- AU：17笔，+276,190（占 Long 总盈利的 86%）
- RB：3笔，+79,885
- HC：4笔，+56,100
- I：3笔，+58,850
- 其他 6 个品种合计：-149,727（亏损）

**Strong indication**: Long 盈利高度集中于 AU（86%）。如果剔除 AU，Long 总体亏损。

**按年**：
- 2023：26笔，+339,905（占 Long 总盈利的 106%）
- 2024：13笔，-64,565（亏损）
- 2025：20笔，+45,958

**Confirmed**: Long 盈利高度集中于 2023 年。2024 年 Long 亏损，2025 年小幅盈利。

**结论**：Long 的盈利不具备跨品种、跨年份的稳定性。**Insufficient sample**：hs_bottom 仅 4 笔，不能作为稳定性证据。

---

## 5. double_top 诊断

### 5.1 总览

- 总计：58笔（全部为 Short，无 Long）
- PnL：-631,535
- 胜率：12.1%
- PF：0.32

### 5.2 Direction × Regime 拆解

| Direction | Regime | Trades | PnL | Win Rate | PF |
|-----------|--------|--------|-----|----------|----|
| Short | mid | 49 | -499,022 | 14.3% | 0.37 |
| Short | high | 9 | -132,514 | 0.0% | 0.00 |

**Confirmed**: `double_top × Short × mid` 仍然是主要亏损单元（49笔，-499k，占 double_top 总亏损的 79%）。

此前（V1-4P 时期）发现的 `double_top × Short × mid` 是主要亏损单元，在 R1-A（7形态）下依然成立。

### 5.3 跨年份稳定性

| 年份 | Trades | PnL | Win Rate |
|------|--------|-----|----------|
| 2023 | 18 | -1,403 | 27.8% |
| 2024 | 13 | -204,938 | 7.7% |
| 2025 | 27 | -425,194 | 3.7% |

**Strong indication**: double_top 在 2023 年基本打平（-1.4k），但 2024-2025 年大幅恶化。这不是一个跨年份稳定的亏损模式，而是近期恶化的模式。

**Hypothesis**: 需要 R2-B 进一步验证：是市场环境变化导致，还是样本量问题？

---

## 6. triangle_desc 诊断

### 6.1 总览

- 总计：29笔（全部为 Short，无 Long）
- PnL：-269,037
- 胜率：13.8%
- PF：0.38

### 6.2 Direction × Regime 拆解

| Direction | Regime | Trades | PnL | Win Rate | PF |
|-----------|--------|--------|-----|----------|----|
| Short | mid | 24 | -249,497 | 16.7% | 0.40 |
| Short | high | 5 | -19,540 | 0.0% | 0.00 |

### 6.3 跨年份

| 年份 | Trades | PnL | Win Rate |
|------|--------|-----|----------|
| 2023 | 10 | -145,514 | 10.0% |
| 2024 | 4 | -25,134 | 25.0% |
| 2025 | 15 | -98,389 | 13.3% |

**Strong indication**: triangle_desc 与 double_top 表现出高度相似的亏损模式（Short × mid 为主，低胜率）。但样本量较小（29笔），且 2024 年仅 4 笔。

**重要**：不要直接得出"triangle_desc无效"的结论。当前数据支持的是"在当前机械化定义下，triangle_desc 的 Short 信号表现不佳"，但需要更大样本和 R2-B 的深入验证。

---

## 7. Q9 Opportunity Substitution

### 7.1 严格证据

**Q9 过滤数量**：
- E2 中 Q9 判定 8,287 个信号
- 过滤 7,820 个（94.4%）
- 通过 467 个（5.6%）

**被过滤信号的阻碍类型分布**：
| 阻碍类型 | 数量 | 占比 |
|----------|------|------|
| 整数关口 | 7,084 | 90.6% |
| 前低 | 347 | 4.4% |
| 前高 | 326 | 4.2% |
| MA60支撑 | 33 | 0.4% |
| MA60压制 | 25 | 0.3% |
| MA20压制 | 3 | 0.0% |
| MA20支撑 | 2 | 0.0% |

**Confirmed**: "整数关口"是 Q9 过滤的最主要原因（90.6%）。

**被过滤信号的 Regime 分布**：
- mid：7,161（91.6%）
- high：371（4.7%）
- low：288（3.7%）

**E1/E2 成交集合差异**：
- E1 成交：223笔
- E2 成交：153笔
- 仅 E1 有：215笔
- 仅 E2 有：145笔
- 共有：8笔

**Confirmed**: E1/E2 成交集合重叠度极低（仅 8 笔，5%），说明 5仓位限制导致极强的路径依赖。

**E2 新增交易**：
- 数量：145笔
- PnL：-707,410
- 按 Pattern：
  - double_top：55笔，-559,230
  - triangle_desc：28笔，-245,086
  - double_bottom：50笔，+222,552
  - hs_top：7笔，-129,904
  - triangle_asc：3笔，-12,240
  - hs_bottom：2笔，+16,498

**Confirmed**: E2 通过 Q9 释放的 slot 进入的 145 笔新交易总体亏损（-707k），其中 double_top（-559k）和 triangle_desc（-245k）是主要亏损来源。

### 7.2 无法严格证明的

**无法证明 trade-level 因果映射**：
- 无法证明"某一笔 E2 交易一定是由某一笔被 Q9 过滤的交易替代产生"
- 5仓位限制、信号时间顺序、品种轮动等多因素交织
- 现有数据只能支持 portfolio-level 的分析

**结论**：报告为 **portfolio-level opportunity substitution**，而不是 trade-level 因果。

### 7.3 Q9 的现象总结

1. Q9 过滤了 94% 的候选信号，是一个极重型的过滤器
2. 过滤的主要原因是"整数关口"（90.6%），这是一个值得审视的量化定义
3. Q9 释放的 slot 被新交易占据，但这些新交易总体亏损
4. 不能简单说"Q9 无效"或"Q9 有效"——需要 R2-B 研究 Q9 的过滤质量（被过滤的信号如果成交会怎样？）

---

## 8. Stability 总结

### 8.1 跨年份稳定性

| 维度 | 2023 | 2024 | 2025 | 结论 |
|------|------|------|------|------|
| Short PnL | -210k | -248k | -572k | **Confirmed**: 持续亏损且恶化 |
| Long PnL | +340k | -65k | +46k | **Confirmed**: 不稳定，依赖2023 |
| double_top PnL | -1k | -205k | -425k | **Strong indication**: 近期恶化 |
| triangle_desc PnL | -146k | -25k | -98k | **Insufficient sample**: 2024仅4笔 |

### 8.2 跨品种稳定性

- **Short**：分布在 AU、C、CS、HC 等多个品种，非单一品种问题（**Strong indication**）
- **Long**：高度集中于 AU（86%），不具备跨品种稳定性（**Confirmed**）

---

## 9. Findings Classification

### Confirmed（数据直接支持）

1. `double_top × Short × mid` 是 E2 最大亏损单元（49笔，-499k，占总亏损70%）
2. E2 Short 总体大幅亏损（94笔，-1,030k，胜率11.7%）
3. Short 在 2023/2024/2025 三年持续亏损且逐年恶化
4. E2 Long 盈利（+321k）高度集中于 AU（86%）和 2023年（106%）
5. Q9 在 E2 中过滤了 7,820 个信号（94%），其中 90.6% 是"整数关口"
6. E1/E2 成交集合重叠仅 8 笔，5仓位限制导致极强路径依赖
7. E2 新增的 145 笔交易总体亏损（-707k）

### Strong indication（数据明显支持但不是严格因果）

1. Short 亏损分布在多个品种，非单一品种问题
2. double_top 在 2023 年打平、2024-2025年恶化（可能是环境变化）
3. triangle_desc 与 double_top 有相似的亏损模式，值得继续研究
4. Long 的 double_bottom 盈利不具备跨年份稳定性

### Hypothesis（需要 R2-B 进一步验证）

1. double_top 恶化是市场环境变化还是样本问题？
2. Q9 的"整数关口"定义是否过于严格？被过滤的信号如果成交会怎样？
3. triangle_desc 的机械化定义是否需要调整？（R2 范畴，不在本阶段）
4. Short 系统性弱势的根本原因是什么？（方向？形态定义？市场结构？）

### Insufficient sample（样本不足）

1. hs_bottom 仅 4 笔，不能作为稳定性证据
2. hs_top 仅 7 笔（Short），全部亏损但样本小
3. triangle_asc 仅 4 笔（Long），全部亏损但样本小
4. triangle_desc × 2024 仅 4 笔

---

## 附录：数据文件

- `reports/r2a_E1_trades.csv`：E1 逐笔交易（含审计字段）
- `reports/r2a_E2_trades.csv`：E2 逐笔交易（含审计字段）
- `reports/r2a_E1_blocked.csv`：E1 被过滤信号（含 blocked_reason）
- `reports/r2a_E2_blocked.csv`：E2 被过滤信号（含 blocked_reason）
- `reports/r2a_E1_q9log.csv`：E1 Q9 判定日志
- `reports/r2a_E2_q9log.csv`：E2 Q9 判定日志
- `reports/r2a_pattern_direction_regime.csv`：三维诊断表
- `scripts/r2a_diagnosis.py`：诊断分析脚本

## 附录：审计字段说明

本次 R2-A 新增的实验审计字段（不改变策略行为）：

**Trade 记录新增**：
- `trade_id`：交易序号
- `signal_id`：信号标识（product_YYYYMMDD_HHMM）
- `experiment_id`：实验标识（E1/E2）
- `config_hash`：配置哈希（前16位）
- `Q8_status`：passed/filtered/n/a
- `Q9_status`：passed/filtered/disabled/n/a
- `position_slot`：开仓时已有持仓数

**Blocked signals**（新增输出）：
- `blocked_reason`：Q8过滤/Q9过滤/急涨急跌过滤/流动性过滤/保证金不足/regime过滤/消融过滤/sector limit/max position/其他
- `blocked_stage`：signal（信号级）/ portfolio（组合级）

**Q9 日志**（新增输出）：
- 每个 Q9 判定的明细：product, side, signal_time, pattern, entry_price, target_price, barrier, filtered
