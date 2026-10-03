# 迁移指南（换电脑恢复手册）

适用：更换电脑后，在新电脑上恢复本项目（`china-futures-data-acceptance`，Phase 1.5）。
全程不写入、不索取任何真实凭证明文；凭证只进本机 `.env`，永不提交 Git。

## 0. 前置条件（旧电脑上已完成）

- 已提交 `Phase 1.5 migration freeze`（hash 见提交记录）
- 本仓库已在 GitHub，可直接 clone（无需拷贝文件夹）

## 1. 安装 Python

- 前往 https://www.python.org/downloads/ 下载 **Python 3.10 ~ 3.12**（TqSdk 兼容性最好的是 3.10/3.11）
- Windows 安装时务必勾选 **Add python.exe to PATH**
- 验证：`python --version`（Windows）/ `python3 --version`（macOS）

## 2. 克隆项目

```bash
git clone https://github.com/dz5394-spec/china-futures-data-acceptance.git
cd china-futures-data-acceptance
git log --oneline -3   # 确认能看到 "Phase 1.5 migration freeze"
```

## 3. 创建虚拟环境

```bash
# Windows (PowerShell / CMD)
python -m venv .venv
.\.venv\Scripts\activate

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
```

看到命令行前缀出现 `(.venv)` 即表示激活成功。**此后所有 pip/python 命令都在激活状态下执行。**

## 4. 安装依赖

```bash
pip install --upgrade pip
pip install -r scripts/requirements-data-acceptance.txt
```

> 依赖：`pandas>=2.0`、`tqsdk>=3.10`、`tushare>=1.4`。
> 如安装 TqSdk 报错，先确认 Python 版本在 3.10~3.12 之间；
> Tushare 需配合有效 token 才能真正拉取数据（见第 5 步）。

## 5. 配置环境变量（凭证）

```bash
# Windows (CMD)
copy .env.example .env
# macOS / Linux / PowerShell
cp .env.example .env
```

用编辑器打开 `.env`，填入你自己的凭证：

| 变量 | 说明 | 获取方式 |
|---|---|---|
| `TQ_USER` / `TQ_PASSWORD` | 快期/TqSdk 账号（也支持 `TQSDK_USER` / `TQSDK_PASSWORD` 别名） | 快期官网注册；历史下载需专业版权限 |
| `TUSHARE_TOKEN` | Tushare Pro 接口 token | https://tushare.pro 用户中心 |

⚠️ **安全红线**：
- `.env` 只存在于本机，**永远不要** `git add .env`，不要截图发到群里
- 需要备份凭证请用密码管理器，不要存明文文档

## 6. 检查环境

```bash
python scripts/check_environment.py
```

逐项确认 `[OK]`：
- Python / tqsdk / tushare / pandas / numpy 均为 OK
- 关键目录与文件均为 OK（含 `config/data_acceptance.json` 等）
- `TQ_USER` / `TQ_PASSWORD` / `TUSHARE_TOKEN` 显示 SET（只显示 SET/NOT SET，不打印值）
- Git 仓库 OK，且 `.env 未被 Git 跟踪` 为 OK

## 7. 运行 Phase 1.5 数据验收（需要真实凭证）

```bash
python scripts/data_acceptance_test.py
```

- 验收覆盖：RB / AU / M 的 30 分钟 OHLC + OI、夜盘 `trade_date`、长假、历史换月、双数据源对比
- 退出码：0=全部通过、1=存在 FAIL、2=存在 NOT_RUN（缺凭证/缺依赖时会是 2）
- 报告自动写入 `reports/data_acceptance_report.md`
- **结果判定以真实行情为准**：脚本跑通 ≠ Gate 通过，需按 `docs/PROJECT_STATUS.md` 的 Gate 清单逐项确认
- 无有效凭证时只能记录 `NOT PASSED / BLOCKED`，**不得伪造验收数据**（小型真实结果可存 `data/validation/`）

## 8. 继续项目

1. 更新 `docs/PROJECT_STATUS.md`：填写真实验收结论，Gate 状态改为 PASSED 或保持 NOT PASSED
2. 提交：`git add -A && git commit -m "..."`，推送到 GitHub
3. 只有当 **Phase 1.5 Gate = PASSED** 且 ChatGPT 确认规则冻结后，才进入 CTA-V1
4. 任何策略规则的疑问 → 问 ChatGPT；工程实现问题 → 先出初稿再交 Codex Review

---

*本指南不包含任何真实凭证；照做即可在新电脑完整复现 Phase 1.5 工程环境。*
