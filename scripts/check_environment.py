#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Phase 1.5 环境检查脚本（china-futures-data-acceptance 迁移用）

用途：在换电脑后验证新环境是否就绪；在冻结前自查环境。
只报告 "OK / MISSING" 与 "SET / NOT SET"，绝不输出任何凭证明文。

运行（项目根目录）：
    python scripts/check_environment.py

退出码：0 = 核心环境就绪；1 = 有缺失项（见报告）。
注意：环境就绪 ≠ 数据验收通过，验收需运行 scripts/data_acceptance_test.py 并以真实行情为准。
"""

import json
import os
import subprocess
import sys
from pathlib import Path

# 脚本位于 scripts/，项目根目录是其父目录
ROOT = Path(__file__).resolve().parent.parent

PASS, FAIL = "OK", "MISSING"
results = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, PASS if ok else FAIL, detail))


# ---------- 1. Python 版本 ----------
py = sys.version_info
check("Python >= 3.9", py >= (3, 9), f"{py.major}.{py.minor}.{py.micro}")


# ---------- 2. 关键依赖 ----------
def pkg_version(mod: str):
    try:
        m = __import__(mod)
        return getattr(m, "__version__", "已安装（版本未知）")
    except ImportError:
        return None


tqsdk_v = pkg_version("tqsdk")
tushare_v = pkg_version("tushare")
pandas_v = pkg_version("pandas")
numpy_v = pkg_version("numpy")

check("tqsdk", tqsdk_v is not None, str(tqsdk_v) if tqsdk_v else "")
check("tushare", tushare_v is not None, str(tushare_v) if tushare_v else "")
check("pandas", pandas_v is not None, str(pandas_v) if pandas_v else "")
check("numpy", numpy_v is not None, str(numpy_v) if numpy_v else "")


# ---------- 3. 关键目录 / 文件（按本仓库实际布局） ----------
for rel in ["config", "scripts", "docs", "reports", "data/validation"]:
    check(f"目录 {rel}/", (ROOT / rel).is_dir())

for rel in ["config/data_acceptance.json",
            "scripts/data_acceptance_test.py",
            "scripts/requirements-data-acceptance.txt",
            "scripts/check_environment.py",
            "reports/data_acceptance_report.md",
            "docs/PROJECT_STATUS.md",
            "docs/MIGRATION_GUIDE.md",
            "docs/MIGRATION_MANIFEST.md",
            ".env.example",
            "README.md"]:
    check(f"文件 {rel}", (ROOT / rel).is_file())


# ---------- 4. 配置有效性（不碰凭证） ----------
cfg_path = ROOT / "config" / "data_acceptance.json"
try:
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    check("配置 JSON 可解析", True)
    check("配置 frequency_seconds == 1800",
          cfg.get("frequency_seconds") == 1800, str(cfg.get("frequency_seconds")))
    products = [p.get("symbol") for p in cfg.get("products", [])]
    check("配置品种 RB/AU/M", set(products) == {"RB", "AU", "M"}, ",".join(products))
except Exception as exc:  # noqa: BLE001 —— 配置损坏必须可见
    check("配置 JSON 可解析", False, f"{type(exc).__name__}: {exc}")

req_path = ROOT / "scripts" / "requirements-data-acceptance.txt"
try:
    req_lines = [l.strip() for l in req_path.read_text(encoding="utf-8").splitlines()
                 if l.strip() and not l.strip().startswith("#")]
    check("requirements 非空", len(req_lines) > 0, f"{len(req_lines)} 条")
except Exception as exc:  # noqa: BLE001
    check("requirements 非空", False, f"{type(exc).__name__}: {exc}")


# ---------- 5. 环境变量（只显示 SET / NOT SET，绝不打印值） ----------
def env_set(*names: str) -> bool:
    return any(os.environ.get(n, "").strip() for n in names)


for label, names in [("TQ_USER", ("TQ_USER", "TQSDK_USER")),
                     ("TQ_PASSWORD", ("TQ_PASSWORD", "TQSDK_PASSWORD")),
                     ("TUSHARE_TOKEN", ("TUSHARE_TOKEN",))]:
    ok = env_set(*names)
    check(f"环境变量 {label}", ok, "SET" if ok else "NOT SET")

check(".env 文件", (ROOT / ".env").is_file())


# ---------- 6. Git 状态 ----------
def git_ok(*args):
    try:
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                           text=True, timeout=10)
        return r.returncode == 0, r.stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False, ""


is_repo, _ = git_ok("rev-parse", "--git-dir")
check("Git 仓库", is_repo)

if is_repo:
    ok, tracked = git_ok("ls-files")
    env_tracked = any(line.strip() == ".env" for line in tracked.splitlines())
    check(".env 未被 Git 跟踪", not env_tracked,
          "警告：.env 已被跟踪！" if env_tracked else "")
    ok, status = git_ok("status", "--porcelain")
    dirty = len([l for l in status.splitlines() if l.strip()]) if ok else -1
    check("工作区干净（无未提交改动）", dirty == 0,
          f"{dirty} 个未提交改动" if dirty > 0 else "")


# ---------- 报告 ----------
print("=" * 56)
print("Phase 1.5 环境检查报告 · china-futures-data-acceptance")
print(f"项目根目录: {ROOT}")
print("=" * 56)
width = max(len(n) for n, _, _ in results)
failed = 0
for name, status, detail in results:
    if status == FAIL:
        failed += 1
    line = f"[{status}] {name:<{width}}"
    if detail:
        line += f"  ({detail})"
    print(line)
print("=" * 56)
print(f"结果: {len(results) - failed}/{len(results)} 通过")
if failed:
    print("状态: 环境未就绪，请按 docs/MIGRATION_GUIDE.md 补齐缺失项。")
else:
    print("状态: 核心环境就绪。注意：环境就绪 ≠ 数据验收通过，"
          "验收需运行 scripts/data_acceptance_test.py 并以真实行情为准。")
sys.exit(1 if failed else 0)
