# Phase 1.5 项目状态

仓库：`dz5394-spec/china-futures-data-acceptance`
策略来源：《路遥期货交易系统》（部分概念尚未数学化定义，主观部分不得自行脑补；7 种 K 线形态附件为图片，属 CTA-V2 范畴）

## 当前阶段

**Phase 1.5 — 数据验收**（数据验收框架已实施；真实数据验收未执行）

- 本项目只做数据验收：不包含交易策略、回测或实盘代码
- 当前禁止事项：不得开始 CTA-V1、不得定义"粘合"/形态等主观策略概念、不得编造验收结果

## 已完成

- 项目结构：`config/`、`scripts/`（含 `acceptance/` 框架包）、`reports/`、`docs/`、`data/validation/`、`tests/`
- **数据验收框架**（`scripts/acceptance/`，commit `Phase 1.5 data acceptance framework`）：
  - `models.py`：统一结果模型 `CheckResult(check_name/category/status/severity/message/evidence)`；Status ∈ {PASS, FAIL, BLOCKED}，Severity ∈ {CRITICAL, IMPORTANT, MINOR}；`Bar` 标准化数据结构
  - `adapters.py`：`TqSdkAdapter`（DataDownloader→临时CSV，读完即删）、`TushareAdapter`（ft_mins/fut_trade_cal/fut_mapping）；依赖/凭证缺失抛 `AdapterUnavailable`，调用方转 BLOCKED
  - `normalize.py`：双源行 → 标准化 Bar；Tushare 无原生 open_oi 记 None 不补造；夜盘≥20:00 归属下一交易日（依据交易日历）
  - `validation.py`：检查套件 —— 字段 schema（CRITICAL）、去重、OHLC 合理性、断档、时间戳惯例（对齐网格但语义无法确认时标 BLOCKED，不猜）、OI 跳变、夜盘 trade_date 归属（CRITICAL）、AU 跨午夜、主力映射/换月
  - `compare.py`：双源比较 exact/minor/significant/missing 四档（阈值来自配置）
  - `report.py`：自动生成 `reports/data_acceptance_report.md`，区分"没发现问题"与"无法验证"
  - `scripts/data_acceptance_test.py`：框架入口，CLI 兼容（`--config`/`--report`，退出码 0/1/2 不变）
- **测试体系**：`tests/` 34 个单测全过（synthetic fixtures：正常/坏 OHLC、重复、断档、缺字段、OI 缺失/跳变、夜盘跨自然日、长假边界、时间戳语义、换月、双源对齐）；`pytest` 已加入 requirements
- 验收配置：`config/data_acceptance.json`（RB/AU/M，5 个窗口，2024-01-02~2024-03-29 主力映射窗口，阈值；Schema 未改动）
- 迁移固化件：`docs/MIGRATION_GUIDE.md`、`docs/MIGRATION_MANIFEST.md`、`scripts/check_environment.py`（凭证只显示 SET/NOT SET）、`.env.example`、`.gitignore`（已覆盖 `.env`）
- 安全检查通过：无密码/Token 入库、无绝对路径、无大文件

## 已实现但未真实验证

- **框架的真实数据运行（第 1 次，2026-10-03）**：用 Deyun 的天勤账号真实跑过 —— 登录成功（11 次 websocket 连接建立），但该账号**无历史数据下载权限**（`您的账户不支持下载历史数据功能，需要购买后才能使用`），11 个窗口 0 bar；Tushare token 缺失，映射/双源比较 BLOCKED。结论：框架真实链路已打通，失败原因明确且已如实记录
- 时间戳语义（bar 代表开盘还是收盘）——框架按规范标 BLOCKED，待供应商文档或参考 bar 确认

> 规则：本节所有条目在拿到真实行情结果之前，不得移入"已完成"。

## 尚未完成

- 用真实 TqSdk/Tushare 凭证跑通 `scripts/data_acceptance_test.py`（注意：TqSdk 历史下载需专业版权限；Tushare 分钟/映射接口可能需要相应积分）
- 双数据源对比结论（时间戳语义、两源字段差异分布）
- 按真实结果更新 `reports/data_acceptance_report.md`

## 当前阻塞原因

- **天勤账号无历史数据下载权限**（2026-10-03 真实验实：账号有效、登录成功，但下载被拒，需购买专业版 https://www.shinnytech.com/tqsdk-buy/）
- **无 Tushare token**（`TUSHARE_TOKEN` 未提供；期货分钟/映射/日历接口需相应权限或积分）
- 在以上任一解决前，真实小样本验收无法取得数据；框架行为正确（FAIL/BLOCKED 如实记录，不伪造）

## Phase 1.5 Gate 判定

```
Phase 1.5 Gate: NOT PASSED
```

判定依据（只勾选有**真实运行证据**的项）：

- [ ] 真实凭证下 `scripts/data_acceptance_test.py` 完整跑通（退出码 0）
- [ ] RB / AU / M 的 30 分钟 OHLC + OI 与第二数据源交叉验证一致
- [ ] 夜盘 trade_date、长假、历史换月边界 case 有记录结论
- [ ] `reports/data_acceptance_report.md` 已按真实结果更新

**以上任一项未满足 → Gate 保持 NOT PASSED。框架代码完成 ≠ Gate 通过。**

## 下一阶段 Gate（进入 CTA-V1 的前置条件）

1. Phase 1.5 Gate = PASSED（真实数据验收通过）
2. 策略规则冻结版本确认（客观化、机械化规则清单；主观概念需先数学化定义）
3. Codex 对验收框架与核心逻辑完成关键审查（稀缺资源，用在刀刃上）

---

*最后更新：2026-10-03 · 框架提交：Phase 1.5 data acceptance framework*
