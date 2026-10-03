# 迁移清单（Migration Manifest）

冻结提交：`Phase 1.5 migration freeze`（hash 见提交记录）

## 一、必须迁移（随项目走，已在 Git 中）

| 类别 | 内容 | 状态 |
|---|---|---|
| 代码 | `scripts/data_acceptance_test.py`、`scripts/check_environment.py` | ☑ |
| 配置 | `config/data_acceptance.json`、`.env.example`、`scripts/requirements-data-acceptance.txt` | ☑ |
| 文档 | `README.md`、`docs/PROJECT_STATUS.md`、`docs/MIGRATION_GUIDE.md`、`docs/MIGRATION_MANIFEST.md` | ☑ |
| 报告 | `reports/data_acceptance_report.md`（只记录真实跑过的结果；当前为诚实版"未实测"） | ☑ |
| 验收小数据 | `data/validation/`（小型真实验收结果；当前为空） | ☑ |
| Git 历史 | 完整提交历史（`Add Phase 1.5 data acceptance project` → 布局调整 → `Phase 1.5 migration freeze`，未做 destructive 操作） | ☑ |
| 忽略规则 | `.gitignore`（已含 `.env`、`.venv/`、`__pycache__/` 等） | ☑ |

迁移方式：新电脑 `git clone https://github.com/dz5394-spec/china-futures-data-acceptance.git` 即可。

## 二、不需要迁移（留在旧电脑 / 可重建）

- `.venv/`、`venv/` —— 虚拟环境，新电脑按指南重建
- `__pycache__/`、`*.py[cod]` —— Python 缓存
- `outputs/`、`work/` —— 本地工作目录（已在 `.gitignore`）
- IDE 配置：`.vscode/`、`.idea/`
- 系统文件：`.DS_Store`、`Thumbs.db`

> 注意：**不要忽略整个 `data/`** —— `data/validation/` 下的小型验收结果需要进 Git；
> 大型历史行情数据不进 Git（体积大、且可重新下载，见 `.gitignore` 的 `data/raw/`、`data/cache/` 规则）。

## 三、新电脑需要重新配置（无法随项目迁移）

1. Python 解释器（3.10 ~ 3.12）—— 按 `docs/MIGRATION_GUIDE.md` 第 1 步安装
2. 虚拟环境 `.venv/` —— 第 3 步重建
3. pip 依赖 —— 第 4 步 `pip install -r scripts/requirements-data-acceptance.txt`
4. `.env` 凭证文件 —— 从 `.env.example` 复制后手工填入（`TQ_USER` / `TQ_PASSWORD` / `TUSHARE_TOKEN`）
5. TqSdk 专业版历史下载权限、Tushare 对应接口积分 —— 按账号实际情况准备

## 四、换电脑后**无需重复做**的工作（已固化）

- ☑ 验收脚本初稿（`scripts/data_acceptance_test.py` 377 行，含双源逻辑、夜盘归属、换月映射、对比分级）
- ☑ 验收配置口径（`config/data_acceptance.json`：RB/AU/M、5 个窗口、映射窗口、阈值）
- ☑ 诚实版验收报告（未实测的结论，新电脑直接复用"未实测"状态，不重写）
- ☑ 依赖下限版本（`pandas>=2.0`、`tqsdk>=3.10`、`tushare>=1.4`）
- ☑ 目录布局（`config/`、`scripts/`、`reports/`、`docs/`、`data/validation/`，与 README 及脚本默认参数一致）

> 原则：凡已提交进 Git 且有真实证据的内容，换电脑后直接使用，不重新做；
> 凡当时因缺凭证/缺环境没跑通的，换电脑后**第一次**要补跑（这是 Phase 1.5 Gate 的要求，不是重复劳动）。

## 五、换电脑后**还需要完成**的工作

- 用真实凭证跑通 `scripts/data_acceptance_test.py`，更新 `reports/data_acceptance_report.md`
- Phase 1.5 Gate 判定（PASSED / NOT PASSED），见 `docs/PROJECT_STATUS.md`
- Gate 通过后：ChatGPT 确认策略冻结版 → Codex Review → 方可进入 CTA-V1
