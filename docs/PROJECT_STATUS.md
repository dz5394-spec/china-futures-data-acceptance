# Phase 1.5 项目状态（迁移冻结）

仓库：`dz5394-spec/china-futures-data-acceptance`
冻结提交：`Phase 1.5 migration freeze`（hash 见提交记录）

## 当前阶段

**Phase 1.5 — 数据验收 + 项目迁移固化**

- 策略来源：《路遥期货交易系统》（部分概念尚未数学化定义，以 ChatGPT 冻结版为准，不得自行修改规则）
- 本项目只做数据验收：不包含交易策略、回测或实盘代码
- 当前禁止事项：不得开始 CTA-V1、不得修改交易规则、不得编造验收结果

## 已完成

- 项目结构建立：`config/`、`scripts/`、`reports/`、`docs/`、`data/validation/`
- 数据验收脚本初稿：`scripts/data_acceptance_test.py`（377 行）
  - TqSdk `DataDownloader` 拉 1800 秒窗口 → 临时 CSV（读完即删，不落盘原始行情）
  - Tushare `ft_mins(freq=30min)` / `fut_mapping` / `fut_trade_cal`
  - 校验 8 字段（datetime/open/high/low/close/volume/open_oi/close_oi）、去重、OHLC 合理性、断档、OI 跳变、时间戳惯例
  - 夜盘 ≥20:00 归属下一实际交易日；AU 跨午夜单独校验；历史换月映射（不用当前主力回填）
  - 双源对比按 exact / minor / significant / missing 四档统计
  - 凭证只从环境变量读取，绝不打印；退出码 0=全过、1=有 FAIL、2=有 NOT_RUN
- 验收配置：`config/data_acceptance.json`
  - 品种 RB（SHFE）、AU（SHFE）、M（DCE）；30 分钟（1800 秒）K 线
  - 5 个窗口：普通日盘、普通夜盘、AU 周五跨午夜、国庆长假前后
  - 2024-01-02 ~ 2024-03-29 日度主力映射窗口；差异阈值已定义
- 验收报告（诚实版）：`reports/data_acceptance_report.md` —— 明确记录未调用任何外部行情 API、未伪造结果
- 依赖清单：`scripts/requirements-data-acceptance.txt`（`pandas>=2.0`、`tqsdk>=3.10`、`tushare>=1.4`，真实下限版本）
- 安全检查通过：无密码/Token 入库、无绝对路径、无大文件；`.gitignore` 已覆盖 `.env`

## 已实现但未真实验证（Draft）

- **整个验收脚本的实际运行**：取数、夜盘归属、换月映射、双源交叉验证逻辑均为初稿，**从未在有有效凭证的环境下跑过**
- Tushare `ft_mins` 原生缺少 `open_oi`（脚本如实处理为缺失，不补造）——该限制已在报告中记录，待实测确认影响面

> 规则：本节所有条目在拿到真实行情结果之前，不得移入"已完成"。

## 尚未完成

- 用真实 TqSdk/Tushare 凭证跑通 `scripts/data_acceptance_test.py`
- 双数据源对比结论（时间戳是 bar 起点还是终点、两源字段差异分布等）
- 按真实结果更新 `reports/data_acceptance_report.md`

## 当前阻塞原因

- 编写环境无 Python 运行时（报告原文："当前工作区没有 Python 运行时"）
- 未配置 `TQ_USER` / `TQ_PASSWORD`（或 `TQSDK_USER` / `TQSDK_PASSWORD`）及 `TUSHARE_TOKEN`
- TqSdk 历史下载需要专业版权限、Tushare 分钟/映射接口可能需要相应积分——均未验证

## Phase 1.5 Gate 判定

```
Phase 1.5 Gate: NOT PASSED
```

判定依据（只勾选有**真实运行证据**的项）：

- [ ] 真实凭证下 `scripts/data_acceptance_test.py` 完整跑通（退出码 0）
- [ ] RB / AU / M 的 30 分钟 OHLC + OI 与第二数据源交叉验证一致
- [ ] 夜盘 trade_date、长假、历史换月边界 case 有记录结论
- [ ] `reports/data_acceptance_report.md` 已按真实结果更新

**以上任一项未满足 → Gate 保持 NOT PASSED。**

## 下一阶段 Gate（进入 CTA-V1 的前置条件）

1. Phase 1.5 Gate = PASSED（真实数据验收通过）
2. ChatGPT 确认策略规则冻结版本（客观化、机械化规则清单）
3. Codex 完成对验收脚本与工程结构的 Review

---

*最后更新：2026-10-03 · 冻结提交：Phase 1.5 migration freeze*
