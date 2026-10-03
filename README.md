# 中国期货历史数据验收

Phase 1.5 的小样本数据验收项目，用于在 CTA 策略开发前验证 TqSdk（天勤）和 Tushare Pro 对 RB、AU、M 的历史 30 分钟行情支持。

项目只做数据验收：字段、持仓量、夜盘交易日归属、历史换月，以及双数据源交叉验证；不包含交易策略、回测或实盘代码。

## 运行

安装 Python 依赖后，配置环境变量 `TQ_USER`、`TQ_PASSWORD` 和 `TUSHARE_TOKEN`，执行：

```powershell
python -m pip install -r scripts/requirements-data-acceptance.txt
python scripts/data_acceptance_test.py
```

结果写入 `reports/data_acceptance_report.md`。脚本只拉取配置内的小窗口，不保存原始行情，也不会插值补全。

## 测试

单元测试只用 synthetic fixtures（不联网、不需要行情凭证），验证框架本身的逻辑：

```powershell
python -m pip install -r scripts/requirements-data-acceptance.txt
python -m pytest tests/ -q
```

 synthetic 数据只能测程序逻辑，不能当作真实数据验收结果。
