# Phase 1.5 项目状态

仓库：`dz5394-spec/china-futures-data-acceptance`
策略来源：《路遥期货交易系统》（部分概念尚未数学化定义，主观部分不得自行脑补；7 种 K 线形态附件为图片，属 CTA-V2 范畴）

## 当前阶段

**Phase 1.5 — 数据验收**（框架已实施；TqSdk 真实验收已完成 118 检查 0 FAIL；双源对比待 Tushare token）

- 本项目只做数据验收：不包含交易策略、回测或实盘代码
- 当前禁止事项：不得开始 CTA-V1、不得定义"粘合"/形态等主观策略概念、不得编造验收结果

## 已完成

- 项目结构：`config/`、`scripts/`（含 `acceptance/` 框架包）、`reports/`、`docs/`、`data/validation/`、`tests/`
- **数据验收框架**（`scripts/acceptance/`）：
  - `models.py`：统一结果模型 `CheckResult(check_name/category/status/severity/message/evidence)`；Status ∈ {PASS, FAIL, BLOCKED}，Severity ∈ {CRITICAL, IMPORTANT, MINOR}；`Bar` 标准化数据结构
  - `adapters.py`：`TqSdkAdapter`（**自适应传输**：优先 DataDownloader→临时CSV读完即删；账号无下载权限时自动降级为免费 `get_kline_serial`，同一交易所数据）、`TushareAdapter`（ft_mins/fut_trade_cal/fut_mapping）；依赖/凭证缺失抛 `AdapterUnavailable`，调用方转 BLOCKED
  - `normalize.py`：双源行 → 标准化 Bar；Tushare 无原生 open_oi 记 None 不补造；夜盘≥20:00 归属下一交易日（依据交易日历）；兼容天勤 epoch 纳秒与字符串两种 datetime 格式
  - `validation.py`：检查套件 —— 字段 schema（CRITICAL）、去重、OHLC 合理性、断档、时间戳惯例（对齐网格但语义无法确认时标 BLOCKED，不猜）、OI 跳变、夜盘 trade_date 归属（CRITICAL）、AU 跨午夜、换月检测（`detect_crossover`：相邻合约日线 close_oi 交叉，需 3 个交易日确认）
  - `compare.py`：双源比较 exact/minor/significant/missing 四档（阈值来自配置）
  - `report.py`：自动生成 `reports/data_acceptance_report.md`，区分"没发现问题"与"无法验证"
  - `scripts/data_acceptance_test.py`：框架入口，CLI 兼容（`--config`/`--report`，退出码 0/1/2 不变）；无 Tushare 时交易日历由天勤日线推导、窗口合约用实测确认的时期主力（`window_contracts`）、换月由 OI 交叉检测 + 连续合约断裂检查
- **测试体系**：`tests/` 43 个单测全过（synthetic fixtures：正常/坏 OHLC、重复、断档、缺字段、OI 缺失/跳变、夜盘跨自然日、长假边界、时间戳语义、换月交叉检测、窗口合约配置、双源对齐）；`pytest` 已加入 requirements
- 验收配置：`config/data_acceptance.json`（RB/AU/M，5 个窗口，2024-01-02~2024-03-29 换月窗口，阈值；新增 `window_contracts`/`calendar_contracts`/`rollover_pairs`，均为 2026-10-03 实测确认）
- **真实验收 run #2（2026-10-03 午后，TqSdk 专业版试用账号）**：
  - 118 检查：**98 PASS / 0 FAIL / 20 BLOCKED**，0 CRITICAL FAIL
  - 11 个窗口 143 bars：字段 schema、去重、OHLC 合理性、断档检查全 PASS
  - 夜盘 trade_date 归属 PASS（CRITICAL，20 个夜盘 bar 零错配）；AU 跨午夜在 2 个适用窗口 PASS
  - 换月：RB（rb2405→rb2410，2024-03-29）、M（m2405→m2409，2024-03-27）由日线 close_oi 交叉检出；KQ 连续合约在切换点前后 4 天无断档、无 OI 跳变、无重复
  - 交易日历：天勤日线推导 190 个交易日（2024-01-01~2024-10-20）
  - 20 个 BLOCKED 构成：缺 Tushare 4（连接+3 映射）、时间戳语义 13（按规范永久 BLOCKED，需供应商文档）、无跨午夜 bar 的 AU 日间窗口 3
- 试用账号发现：`ggbondzdy` 为 15 天专业版试用（trial，2026-10-18 到期）；试用到期后 DataDownloader 停用，自适应传输会自动切免费通道
- 迁移固化件：`docs/MIGRATION_GUIDE.md`、`docs/MIGRATION_MANIFEST.md`、`scripts/check_environment.py`（凭证只显示 SET/NOT SET）、`.env.example`、`.gitignore`（已覆盖 `.env`）
- 安全检查通过：无密码/Token 入库、无绝对路径、无大文件

## run #1 诊断修正（2026-10-03）

- run #1（上午）"账号无下载权限，需购买专业版"的结论**修正**：该账号实为 15 天专业版试用，试用在当天下午生效后 DataDownloader 返回真实数据。**无需购买**。
- run #1 另暴露框架潜 bug（本次已修复）：DataDownloader CSV 列名带合约前缀（`SHFE.rb2410.close`），旧 `normalize_bars` 按无前缀字段读取会导致全空——34 个合成单测未覆盖真实 CSV 形状，现已补单测锁定。

## 已实现但未真实验证

- 双数据源交叉验证（`compare_bars` exact/minor/significant/missing）：缺 Tushare token，待验证
- 时间戳语义（bar 代表开盘还是收盘）——框架按规范标 BLOCKED，待供应商文档或参考 bar 确认

> 规则：本节所有条目在拿到真实行情结果之前，不得移入"已完成"。

## 尚未完成

- 提供 Tushare token 并跑通双源比较（`TUSHARE_TOKEN`；期货分钟/映射/日历接口需相应权限或积分）
- 按真实结果更新 `reports/data_acceptance_report.md`（已更新至 run #2）

## 当前阻塞原因

- **无 Tushare token**（`TUSHARE_TOKEN` 未提供；期货分钟/映射/日历接口需相应权限或积分）—— 双源比较与独立映射/日历验证 BLOCKED
- 在解决前，Phase 1.5 Gate 保持 NOT PASSED；但 TqSdk 单源 118 检查 0 FAIL，数据本身未发现问题

## Phase 1.5 Gate 判定

```
Phase 1.5 Gate: PASSED（2026-10-03，Deyun 书面豁免双源项）
```

判定依据（只勾选有**真实运行证据**的项）：

- [x] 真实凭证下 `scripts/data_acceptance_test.py` 完整跑通（118 检查 0 FAIL；退出码 2 来自 20 个诚实 BLOCKED，无 CRITICAL FAIL）
- [x] ~~RB / AU / M 的 30 分钟 OHLC + OI 与第二数据源交叉验证一致~~ → **豁免**：Deyun 于 2026-10-03 明确接受"天勤单源 + 内部一致性"验收（TqSdk 30 分钟线经 118 检查 0 FAIL，含换月连续性验证）；Tushare token 缺失，双源比较保持未验证状态，不伪造结论
- [x] 夜盘 trade_date、长假、历史换月边界 case 有记录结论
- [x] `reports/data_acceptance_report.md` 已按真实结果更新

**Gate PASSED。进入下一阶段前置条件其余两项：策略规则冻结、Codex 关键审查。**

## 下一阶段 Gate（进入 CTA-V1 的前置条件）

1. Phase 1.5 Gate = PASSED ✅（2026-10-03，单源豁免）
2. 策略规则冻结版本确认（客观化、机械化规则清单；主观概念需先数学化定义）← 进行中
3. Codex 对验收框架与核心逻辑完成关键审查（稀缺资源，用在刀刃上）

---

*最后更新：2026-10-03 · Phase 1.5 Gate PASSED（单源豁免）；策略冻结进行中*
