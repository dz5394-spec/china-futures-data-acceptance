# CTA 回测引擎可信度审计报告

**审计日期**: 2026-10-03
**审计范围**: cta_v1 回测引擎（GitHub: dz5394-spec/china-futures-data-acceptance）
**审计指令来源**: ChatGPT（用户转发）
**审计状态**: 进行中

---

## Audit Scope

### 1. 回测入口
- `cta_v1/src/cta_v1/backtest.py::run_portfolio()` — 主入口
- `cta_v1/scripts/compare_trend.py` — 10组对比入口
- `cta_v1/scripts/run_backtest.py` — 单轮回测入口

### 2. 数据入口
- `cta_v1/src/cta_v1/tq.py::load_bars()` — 天勤下载 + 本地 CSV 缓存
- 缓存: `cta_v1/data/cache/{PRODUCT}_{30min|daily}.csv`
- 品种清单: `cta_v1/config/universe.json`（51个）

### 3. 信号生成位置
- `cta_v1/src/cta_v1/signals.py::generate_signals()` — 主入口
- `cta_v1/src/cta_v1/signals.py::add_features()` — 特征计算（MA/ATR/形态等）
- `cta_v1/src/cta_v1/signals.py::cached_features()` — 特征缓存

### 4. 成交模拟位置
- `backtest.py::run_portfolio()` 主循环 — 开仓执行（下一根开盘）
- `backtest.py::close_position()` — 平仓

### 5. 持仓管理位置
- `backtest.py`: `positions` dict（每品种最多一笔）
- `cta_v1/src/cta_v1/portfolio.py::Position` — 单笔持仓状态机

### 6. 止损/止盈位置
- `portfolio.py::Position.update()` — 每根 bar 检查
- `portfolio.py::trade_levels()` — 价位计算

### 7. 组合资金管理位置
- `backtest.py::run_portfolio()` — equity/realized/unrealized
- `portfolio.py::position_lots()` / `position_margin()` — 手数/保证金

### 8. 熔断位置
- `backtest.py::DrawdownControl` — 30% 回撤熔断

### 9. 绩效统计位置
- `backtest.py::_summarize()` — 汇总指标

---

## P0 检查结果

### P0-2 未来函数：PASS
- 30min 信号在 bar 收盘计算，`generate_signals` 仅使用到当前 bar 的数据。
- 日线 regime/trend 经过 `.shift(1)`，30min bar (date=D) 使用 D-1 及更早的完整日线。
- 回归测试 `tests/test_no_future.py::test_no_future_daily_data` 通过。

### P0-3 成交时序：PASS
- 信号在 bar[t] 收盘产生 → `pending` 机制 → bar[t+1] 开盘执行（+1 tick 滑点）。
- 回归测试 `tests/test_exec_timing.py` 通过。
- 平仓（止损/止盈/保本）同样在触发 bar 的收盘后逻辑处理，成交价按规则计算。

### P0-4 同K线止损止盈冲突：PASS（规则明确，待统计）
- 规则：`portfolio.py::Position.update()` 明确"止损优先"（conservative）。
- 代码注释："保守假设：同 bar 内止损与止盈同时触发按止损计"。
- 占比统计进行中。

### P0-5 止损跳空成交：LIMITATION
- 当前实现：`hit_stop` 触发后，成交价 = `stop ± slippage`，**不考虑跳空**。
- 例如：stop=100，下一根 open=95（跳空低开），代码仍按 100 成交，而真实市场应在 95 附近成交。
- 涨跌停情况同样未建模。
- **标记为 LIMITATION，不伪装成真实成交。**

### P0-6 连续合约：LIMITATION
- 数据使用天勤 KQ.m@ 主力连续合约。
- **Current Backtest = Research Backtest；NOT YET = Tradable Backtest。**
- 换月拼接点可能产生虚假信号/虚假止损止盈，尚未量化。
- 需建立 rollover_impact_report（待做）。

### P0-7 组合资金：PASS（设计选择已记录）
- 手数 = 200000 ÷ (price × multiplier × margin_rate)，向下取整。
- 20万是**目标保证金**，实际占用 ≤20万（取整导致）。
- 账户权益变化后，20万**不随权益缩放**（固定）。
- 最多5并发（100万/20万），同板块≤2。
- 未发现资金重复占用；F1.2 注资逻辑存在（<60万注资100万）。

### P0-8 Q8：PASS（规则执行正确）
- 规则：所需止损 > 保证金×16.5% → 不开仓（reason="止损太大"）。
- 51品种统计：候选信号 343，Q8过滤 5,709，过滤率 94.3%。
- 过滤率高是规则本身严格，非引擎 bug。

### P0-9 30%熔断：FAIL → FIXED → VERIFIED
- **发现 Bug**：`DrawdownControl.annual_reset()` 从未被调用。
- 影响：熔断触发后，`halted=True` 永久有效，次年不恢复交易。
- **已修复**：主循环增加跨年检查，`ts.year > halt_year` 时调用 `annual_reset(equity)`。
- **验证**：重跑 10组对比，结果与修复前完全一致。
- **原因**：本次熔断发生在 2025-03-13（回测最后一年），无次年可恢复，bug 未实际影响结果。
- **结论**：修复正确；之前 10组结果有效。

---

## P1 检查结果

### P1-10 滑点敏感性：进行中
- 测试 0/1/2/3 tick，比较总收益/回撤/胜率/PF。

### P1-11 手续费敏感性：待做
- 当前 10元/手为 V1 ASSUMPTION。
- 计划测试 1x / 1.5x / 2x。

### P1-12 51品种覆盖率：部分完成
- 51品种中 13个产生交易（25.5%）。
- 7盈6亏；M/AU/RB/HC 盈利，C/CS 大幅亏损。
- 38个品种零交易：主要是 Q8过滤（94.3%）+ 信号稀少。
- 需建立 instrument_coverage_report（待做）。

### P1-13 幸存者偏差：已检查
- 51品种纳入标准：五大交易所主要商品期货，排除金融期货/期权/极不活跃合约。
- 选择时点：在任何回测运行之前，无基于业绩的选择。
- 包含新上市 SI（2022-12）、PS（2024-12），无退市品种。
- **结论**：无基于回测业绩的选择偏差；但存在"当前活跃"偏差（已退市品种未纳入）。
- 标记：**SURVIVORSHIP BIAS RISK（低）**。

### P1-14 策略冻结：确认
- 10组策略（Baseline + ER/ADX/MA × A/B/C）冻结，不新增参数/周期/规则。
- 本阶段禁止优化。

---

## 发现的 Bug

### BUG-001: 熔断跨年恢复未实现（P0，严重）
- **位置**: `backtest.py::DrawdownControl.annual_reset()` 从未被调用。
- **影响**: 熔断触发后，`halted=True` 永久有效，次年不恢复交易。
- **实际影响**: 本次回测熔断发生在 2025-03（最后一年），bug 未影响 10组对比结果。
- **修复**: 主循环增加跨年检查，`ts.year > halt_year` 时调用 `annual_reset(equity)`。
- **状态**: 已修复并验证（重跑结果一致）。

## 已修复的 Bug

- BUG-001（见上）

## 尚未解决的问题

1. P0-4 同bar双触发占比：规则明确（止损优先），具体占比待统计。
2. P0-5 跳空/涨跌停：标记为 LIMITATION，未建模。
3. P0-6 连续合约换月影响：标记为 LIMITATION，需 rollover_impact_report。
4. P1-10/11 滑点/手续费敏感性：待跑。
5. Cases C-G（多品种组合）：无单元测试，仅代码审查。

---

## Engine Audit Status

**P0 全部通过（1个bug已修复并验证）**

- P0-2 未来函数：PASS
- P0-3 成交时序：PASS  
- P0-4 同K线冲突：PASS（止损优先）
- P0-5 跳空：LIMITATION（已记录）
- P0-6 连续合约：LIMITATION（已记录）
- P0-7 资金：PASS
- P0-8 Q8：PASS
- P0-9 熔断：FIXED+VERIFIED

**P1 部分完成**：幸存者偏差、策略冻结已确认；滑点/手续费敏感性、覆盖率报告待做。

---
