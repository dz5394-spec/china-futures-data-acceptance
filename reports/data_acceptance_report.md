# Phase 1.5 — 中国期货历史数据小样本验收报告

## 汇总

- 检查总数：118；PASS 98 / FAIL 0 / BLOCKED 20
- CRITICAL 级 FAIL：0

> PASS = 测试没有发现问题；FAIL = 发现明确问题；BLOCKED = 因条件不足无法验证（缺凭证/缺依赖/缺日历/语义无法确认），不是"没问题"。

## 数据源与方式

- **TqSdk / 天勤**：自适应传输 —— 优先 `tqsdk.tools.DataDownloader`（专业版/试用；1800 秒、临时 CSV，读完即删）；账号无下载权限时自动降级为免费 `get_kline_serial`（同一交易所数据；实测返回合约全历史，按窗口过滤）。本次运行实际使用的传输方式见 `tqsdk/transport` 检查。
- **Tushare Pro**：`fut_mapping`、`fut_trade_cal`、`ft_mins(freq=30min)`；分钟与映射接口可能要求独立权限/积分。
- 本脚本只读取配置中的 5 个短窗口及 2024-01-02 至 2024-03-29 的日度主力映射；不保存原始行情、不插值。

## 本次运行范围与实际取数

| 来源 | 标准化 bar 数 | 说明 |
|---|---|---|
| tqsdk | 227 | 仅实际 API 返回的 bars |
| tushare | 0 | 未取得数据 |

配置窗口：normal_day (2024-05-08 08:45:00 ~ 2024-05-08 15:15:00); ordinary_night (2024-05-08 20:45:00 ~ 2024-05-08 23:15:00); cross_midnight_friday (2024-05-09 20:45:00 ~ 2024-05-10 03:00:00); holiday_before (2024-09-26 20:45:00 ~ 2024-09-27 03:00:00); holiday_after (2024-10-08 08:45:00 ~ 2024-10-08 15:15:00)

## 检查明细

| 检查 | 类别 | 状态 | 严重度 | 结果 |
|---|---|---|---|---|
| tushare/connect | connect | BLOCKED | CRITICAL | 缺 Tushare 凭证：请设置 TUSHARE_TOKEN |
| tushare/RB/mapping | mapping | BLOCKED | IMPORTANT | Cannot build historical actual-contract mapping without Tushare |
| tushare/AU/mapping | mapping | BLOCKED | IMPORTANT | Cannot build historical actual-contract mapping without Tushare |
| tushare/M/mapping | mapping | BLOCKED | IMPORTANT | Cannot build historical actual-contract mapping without Tushare |
| tqsdk/RB/calendar | calendar | PASS | CRITICAL | 190 trading days derived from TqSdk daily bars (2024-01-01~2024-10-20); no Tushare fut_trade_cal |
| tqsdk/AU/calendar | calendar | PASS | CRITICAL | 190 trading days derived from TqSdk daily bars (2024-01-01~2024-10-20); no Tushare fut_trade_cal |
| tqsdk/M/calendar | calendar | PASS | CRITICAL | 190 trading days derived from TqSdk daily bars (2024-01-01~2024-10-20); no Tushare fut_trade_cal |
| tqsdk/RB/rollover | mapping | PASS | IMPORTANT | rollover detected: SHFE.rb2405 -> SHFE.rb2410 on 2024-03-29 (daily close_oi crossover, TqSdk; no Tushare fut_mapping) |
| tqsdk/RB/rollover_continuity/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/RB/rollover_continuity/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/RB/rollover_continuity/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/RB/rollover_continuity/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/RB/rollover_continuity/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/RB/rollover_continuity/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/RB/night_trade_date | time | PASS | CRITICAL | night bars=28, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/AU/rollover | mapping | PASS | IMPORTANT | no contract switch inside 20240102-20240329 (SHFE.au2406 vs SHFE.au2412); continuity check skipped |
| tqsdk/M/rollover | mapping | PASS | IMPORTANT | rollover detected: DCE.m2405 -> DCE.m2409 on 2024-03-27 (daily close_oi crossover, TqSdk; no Tushare fut_mapping) |
| tqsdk/M/rollover_continuity/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/M/rollover_continuity/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/M/rollover_continuity/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/M/rollover_continuity/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/M/rollover_continuity/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/M/rollover_continuity/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/M/night_trade_date | time | PASS | CRITICAL | night bars=20, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/RB/normal_day/contract | mapping | PASS | MINOR | no Tushare mapping; using volume-verified actual contract SHFE.rb2410 (window_contracts); not a stitched continuous series |
| tqsdk/RB/normal_day/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/RB/normal_day/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/RB/normal_day/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/RB/normal_day/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/RB/normal_day/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/RB/normal_day/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/RB/night_trade_date | time | PASS | CRITICAL | night bars=0, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/RB/ordinary_night/contract | mapping | PASS | MINOR | no Tushare mapping; using volume-verified actual contract SHFE.rb2410 (window_contracts); not a stitched continuous series |
| tqsdk/RB/ordinary_night/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/RB/ordinary_night/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/RB/ordinary_night/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/RB/ordinary_night/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/RB/ordinary_night/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/RB/ordinary_night/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/RB/night_trade_date | time | PASS | CRITICAL | night bars=4, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/RB/holiday_after/contract | mapping | PASS | MINOR | no Tushare mapping; using volume-verified actual contract SHFE.rb2501 (window_contracts); not a stitched continuous series |
| tqsdk/RB/holiday_after/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/RB/holiday_after/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/RB/holiday_after/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/RB/holiday_after/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/RB/holiday_after/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/RB/holiday_after/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/RB/night_trade_date | time | PASS | CRITICAL | night bars=0, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/AU/normal_day/contract | mapping | PASS | MINOR | no Tushare mapping; using volume-verified actual contract SHFE.au2406 (window_contracts); not a stitched continuous series |
| tqsdk/AU/normal_day/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/AU/normal_day/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/AU/normal_day/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/AU/normal_day/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/AU/normal_day/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/AU/normal_day/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/AU/night_trade_date | time | PASS | CRITICAL | night bars=0, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/AU/cross_midnight | time | BLOCKED | CRITICAL | cross-midnight bars=0, bad assignment=0; post-midnight session belongs to its calendar date's trading day |
| tqsdk/AU/ordinary_night/contract | mapping | PASS | MINOR | no Tushare mapping; using volume-verified actual contract SHFE.au2406 (window_contracts); not a stitched continuous series |
| tqsdk/AU/ordinary_night/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/AU/ordinary_night/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/AU/ordinary_night/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/AU/ordinary_night/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/AU/ordinary_night/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/AU/ordinary_night/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/AU/night_trade_date | time | PASS | CRITICAL | night bars=5, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/AU/cross_midnight | time | BLOCKED | CRITICAL | cross-midnight bars=0, bad assignment=0; post-midnight session belongs to its calendar date's trading day |
| tqsdk/AU/cross_midnight_friday/contract | mapping | PASS | MINOR | no Tushare mapping; using volume-verified actual contract SHFE.au2406 (window_contracts); not a stitched continuous series |
| tqsdk/AU/cross_midnight_friday/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/AU/cross_midnight_friday/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/AU/cross_midnight_friday/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/AU/cross_midnight_friday/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/AU/cross_midnight_friday/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/AU/cross_midnight_friday/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/AU/night_trade_date | time | PASS | CRITICAL | night bars=6, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/AU/cross_midnight | time | PASS | CRITICAL | cross-midnight bars=5, bad assignment=0; post-midnight session belongs to its calendar date's trading day |
| tqsdk/AU/holiday_before/contract | mapping | PASS | MINOR | no Tushare mapping; using volume-verified actual contract SHFE.au2412 (window_contracts); not a stitched continuous series |
| tqsdk/AU/holiday_before/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/AU/holiday_before/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/AU/holiday_before/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/AU/holiday_before/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/AU/holiday_before/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/AU/holiday_before/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/AU/night_trade_date | time | PASS | CRITICAL | night bars=6, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/AU/cross_midnight | time | PASS | CRITICAL | cross-midnight bars=5, bad assignment=0; post-midnight session belongs to its calendar date's trading day |
| tqsdk/AU/holiday_after/contract | mapping | PASS | MINOR | no Tushare mapping; using volume-verified actual contract SHFE.au2412 (window_contracts); not a stitched continuous series |
| tqsdk/AU/holiday_after/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/AU/holiday_after/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/AU/holiday_after/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/AU/holiday_after/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/AU/holiday_after/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/AU/holiday_after/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/AU/night_trade_date | time | PASS | CRITICAL | night bars=0, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/AU/cross_midnight | time | BLOCKED | CRITICAL | cross-midnight bars=0, bad assignment=0; post-midnight session belongs to its calendar date's trading day |
| tqsdk/M/normal_day/contract | mapping | PASS | MINOR | no Tushare mapping; using volume-verified actual contract DCE.m2409 (window_contracts); not a stitched continuous series |
| tqsdk/M/normal_day/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/M/normal_day/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/M/normal_day/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/M/normal_day/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/M/normal_day/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/M/normal_day/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/M/night_trade_date | time | PASS | CRITICAL | night bars=0, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/M/ordinary_night/contract | mapping | PASS | MINOR | no Tushare mapping; using volume-verified actual contract DCE.m2409 (window_contracts); not a stitched continuous series |
| tqsdk/M/ordinary_night/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/M/ordinary_night/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/M/ordinary_night/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/M/ordinary_night/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/M/ordinary_night/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/M/ordinary_night/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/M/night_trade_date | time | PASS | CRITICAL | night bars=4, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/M/holiday_after/contract | mapping | PASS | MINOR | no Tushare mapping; using volume-verified actual contract DCE.m2501 (window_contracts); not a stitched continuous series |
| tqsdk/M/holiday_after/fields | schema | PASS | CRITICAL | All required 30-minute fields present |
| tqsdk/M/holiday_after/duplicates | ohlc | PASS | IMPORTANT | duplicate bars=0 |
| tqsdk/M/holiday_after/ohlc | ohlc | PASS | CRITICAL | invalid OHLC bars=0 |
| tqsdk/M/holiday_after/gaps | calendar | PASS | IMPORTANT | unexplained 30-90 minute gaps=0; longer exchange session breaks are not counted |
| tqsdk/M/holiday_after/timestamp | time | BLOCKED | IMPORTANT | bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics |
| tqsdk/M/holiday_after/oi_jumps | oi | PASS | IMPORTANT | suspected OI jumps=0; requires exchange/session review |
| tqsdk/M/night_trade_date | time | PASS | CRITICAL | night bars=0, bad assignment=0; night session (>=20:00) must belong to the next trading day |
| tqsdk/transport | connect | PASS | MINOR | DataDownloader (pro) transport |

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
- `tqsdk/RB/rollover_continuity/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics
- `tqsdk/M/rollover_continuity/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics
- `tqsdk/RB/normal_day/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics
- `tqsdk/RB/ordinary_night/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics
- `tqsdk/RB/holiday_after/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics
- `tqsdk/AU/normal_day/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics
- `tqsdk/AU/cross_midnight` [CRITICAL]：cross-midnight bars=0, bad assignment=0; post-midnight session belongs to its calendar date's trading day
- `tqsdk/AU/ordinary_night/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics
- `tqsdk/AU/cross_midnight` [CRITICAL]：cross-midnight bars=0, bad assignment=0; post-midnight session belongs to its calendar date's trading day
- `tqsdk/AU/cross_midnight_friday/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics
- `tqsdk/AU/holiday_before/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics
- `tqsdk/AU/holiday_after/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics
- `tqsdk/AU/cross_midnight` [CRITICAL]：cross-midnight bars=0, bad assignment=0; post-midnight session belongs to its calendar date's trading day
- `tqsdk/M/normal_day/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics
- `tqsdk/M/ordinary_night/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics
- `tqsdk/M/holiday_after/timestamp` [IMPORTANT]：bars align to :00/:30 grid, but bar-start vs bar-end semantics cannot be confirmed from data alone; needs vendor doc or a reference bar with known semantics

## 适用性判断

- **天勤作为主数据源**：本次样本通过后再作条件性结论。
- **Tushare作为备用/校验源**：未实测，当前不能判定满足交叉验证要求。
