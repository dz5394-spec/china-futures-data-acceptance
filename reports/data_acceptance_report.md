# Phase 1.5 — 中国期货历史数据小样本验收报告

## 汇总

- 检查总数：26；PASS 0 / FAIL 11 / BLOCKED 15
- CRITICAL 级 FAIL：11

> PASS = 测试没有发现问题；FAIL = 发现明确问题；BLOCKED = 因条件不足无法验证（缺凭证/缺依赖/缺日历/语义无法确认），不是"没问题"。

## 数据源与方式

- **TqSdk / 天勤**：`tqsdk.tools.DataDownloader`，1800 秒、临时 CSV；需专业版历史下载权限与天勤账户。
- **Tushare Pro**：`fut_mapping`、`fut_trade_cal`、`ft_mins(freq=30min)`；分钟与映射接口可能要求独立权限/积分。
- 本脚本只读取配置中的 5 个短窗口及 2024-01-02 至 2024-03-29 的日度主力映射；不保存原始行情、不插值。

## 本次运行范围与实际取数

| 来源 | 标准化 bar 数 | 说明 |
|---|---|---|
| tqsdk | 0 | 未取得数据 |
| tushare | 0 | 未取得数据 |

配置窗口：normal_day (2024-05-08 08:45:00 ~ 2024-05-08 15:15:00); ordinary_night (2024-05-08 20:45:00 ~ 2024-05-08 23:15:00); cross_midnight_friday (2024-05-09 20:45:00 ~ 2024-05-10 03:00:00); holiday_before (2024-09-26 20:45:00 ~ 2024-09-27 03:00:00); holiday_after (2024-10-08 08:45:00 ~ 2024-10-08 15:15:00)

## 检查明细

| 检查 | 类别 | 状态 | 严重度 | 结果 |
|---|---|---|---|---|
| tushare/connect | connect | BLOCKED | CRITICAL | 缺 Tushare 凭证：请设置 TUSHARE_TOKEN |
| tushare/RB/mapping | mapping | BLOCKED | IMPORTANT | Cannot build historical actual-contract mapping without Tushare |
| tushare/AU/mapping | mapping | BLOCKED | IMPORTANT | Cannot build historical actual-contract mapping without Tushare |
| tushare/M/mapping | mapping | BLOCKED | IMPORTANT | Cannot build historical actual-contract mapping without Tushare |
| sample/RB/normal_day | mapping | BLOCKED | IMPORTANT | No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.rb for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED. |
| tqsdk/RB/normal_day | connect | FAIL | CRITICAL | Exception: 您的账户不支持下载历史数据功能，需要购买后才能使用。升级网址：https://www.shinnytech.com/tqsdk-buy/ |
| sample/RB/ordinary_night | mapping | BLOCKED | IMPORTANT | No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.rb for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED. |
| tqsdk/RB/ordinary_night | connect | FAIL | CRITICAL | Exception: 您的账户不支持下载历史数据功能，需要购买后才能使用。升级网址：https://www.shinnytech.com/tqsdk-buy/ |
| sample/RB/holiday_after | mapping | BLOCKED | IMPORTANT | No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.rb for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED. |
| tqsdk/RB/holiday_after | connect | FAIL | CRITICAL | Exception: 您的账户不支持下载历史数据功能，需要购买后才能使用。升级网址：https://www.shinnytech.com/tqsdk-buy/ |
| sample/AU/normal_day | mapping | BLOCKED | IMPORTANT | No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.au for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED. |
| tqsdk/AU/normal_day | connect | FAIL | CRITICAL | Exception: 您的账户不支持下载历史数据功能，需要购买后才能使用。升级网址：https://www.shinnytech.com/tqsdk-buy/ |
| sample/AU/ordinary_night | mapping | BLOCKED | IMPORTANT | No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.au for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED. |
| tqsdk/AU/ordinary_night | connect | FAIL | CRITICAL | Exception: 您的账户不支持下载历史数据功能，需要购买后才能使用。升级网址：https://www.shinnytech.com/tqsdk-buy/ |
| sample/AU/cross_midnight_friday | mapping | BLOCKED | IMPORTANT | No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.au for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED. |
| tqsdk/AU/cross_midnight_friday | connect | FAIL | CRITICAL | Exception: 您的账户不支持下载历史数据功能，需要购买后才能使用。升级网址：https://www.shinnytech.com/tqsdk-buy/ |
| sample/AU/holiday_before | mapping | BLOCKED | IMPORTANT | No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.au for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED. |
| tqsdk/AU/holiday_before | connect | FAIL | CRITICAL | Exception: 您的账户不支持下载历史数据功能，需要购买后才能使用。升级网址：https://www.shinnytech.com/tqsdk-buy/ |
| sample/AU/holiday_after | mapping | BLOCKED | IMPORTANT | No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.au for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED. |
| tqsdk/AU/holiday_after | connect | FAIL | CRITICAL | Exception: 您的账户不支持下载历史数据功能，需要购买后才能使用。升级网址：https://www.shinnytech.com/tqsdk-buy/ |
| sample/M/normal_day | mapping | BLOCKED | IMPORTANT | No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@DCE.m for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED. |
| tqsdk/M/normal_day | connect | FAIL | CRITICAL | Exception: 您的账户不支持下载历史数据功能，需要购买后才能使用。升级网址：https://www.shinnytech.com/tqsdk-buy/ |
| sample/M/ordinary_night | mapping | BLOCKED | IMPORTANT | No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@DCE.m for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED. |
| tqsdk/M/ordinary_night | connect | FAIL | CRITICAL | Exception: 您的账户不支持下载历史数据功能，需要购买后才能使用。升级网址：https://www.shinnytech.com/tqsdk-buy/ |
| sample/M/holiday_after | mapping | BLOCKED | IMPORTANT | No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@DCE.m for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED. |
| tqsdk/M/holiday_after | connect | FAIL | CRITICAL | Exception: 您的账户不支持下载历史数据功能，需要购买后才能使用。升级网址：https://www.shinnytech.com/tqsdk-buy/ |

## 换月验证

### RB
未取得可验证的历史主力映射；不能以当前主力合约回填。

### AU
未取得可验证的历史主力映射；不能以当前主力合约回填。

### M
未取得可验证的历史主力映射；不能以当前主力合约回填。

## 两源交叉验证

比较键为同一实际月合约与标准化后的 30 分钟时间戳；比较 OHLC、volume、TqSdk `close_oi` 与 Tushare `oi`。Tushare 无原生 `open_oi`，未派生。

| 样本 | 完全相同 | 微小差异 | 明显差异 | 缺失 |
|---|---|---|---|---|
| 无（至少一源未实际返回样本） | 0 | 0 | 0 | 0 |

差异可能来自时间戳语义（bar 起点/终点）、供应商聚合规则、修订时点、会话划分或数据权限；本报告不自行认定原因。

## 尚未验证的问题（BLOCKED 明细）

- `tushare/connect` [CRITICAL]：缺 Tushare 凭证：请设置 TUSHARE_TOKEN
- `tushare/RB/mapping` [IMPORTANT]：Cannot build historical actual-contract mapping without Tushare
- `tushare/AU/mapping` [IMPORTANT]：Cannot build historical actual-contract mapping without Tushare
- `tushare/M/mapping` [IMPORTANT]：Cannot build historical actual-contract mapping without Tushare
- `sample/RB/normal_day` [IMPORTANT]：No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.rb for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED.
- `sample/RB/ordinary_night` [IMPORTANT]：No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.rb for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED.
- `sample/RB/holiday_after` [IMPORTANT]：No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.rb for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED.
- `sample/AU/normal_day` [IMPORTANT]：No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.au for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED.
- `sample/AU/ordinary_night` [IMPORTANT]：No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.au for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED.
- `sample/AU/cross_midnight_friday` [IMPORTANT]：No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.au for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED.
- `sample/AU/holiday_before` [IMPORTANT]：No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.au for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED.
- `sample/AU/holiday_after` [IMPORTANT]：No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@SHFE.au for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED.
- `sample/M/normal_day` [IMPORTANT]：No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@DCE.m for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED.
- `sample/M/ordinary_night` [IMPORTANT]：No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@DCE.m for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED.
- `sample/M/holiday_after` [IMPORTANT]：No historical actual-contract mapping (Tushare unavailable); falling back to TqSdk continuous contract KQ.m@DCE.m for field/OHLC/OI validation only. Rollover and dual-source comparison stay BLOCKED.

## 适用性判断

- **天勤作为主数据源**：未实测，当前不能判定满足研究要求。
- **Tushare作为备用/校验源**：未实测，当前不能判定满足交叉验证要求。
