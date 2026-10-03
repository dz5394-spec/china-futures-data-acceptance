"""P0-2: 未来函数回归测试 — 日线数据不得提前使用。"""
import pandas as pd

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cta_v1.backtest import _prepare_product, load_config


def test_no_future_daily_data():
    """验证：30min bar 在日期 D 使用的日线 regime/trend，必须来自 D-1 及更早的完整日线。

    具体：_prepare_product 中 regime/trend 经过 .shift(1)，
    30min bar (date=D) 映射到的值 == 未 shift 序列在 date=D-1 的值。
    """
    from cta_v1.regime import compute_regime, compute_trend

    cfg = load_config()
    daily = pd.read_csv("data/cache/RB_daily.csv", parse_dates=["datetime"])
    bars = _prepare_product("RB", cfg, {})

    regime = compute_regime(daily, cfg["regime"]["lookback_trading_days"],
                            cfg["regime"]["trend_threshold"],
                            cfg["regime"]["proximity_fraction"])
    trend = compute_trend(daily, cfg)

    # 找一个有交易的日期，验证映射关系
    # 取 2024 年的交易日
    test_dates = [pd.Timestamp("2024-03-05").date(),
                  pd.Timestamp("2024-06-12").date(),
                  pd.Timestamp("2024-09-10").date()]
    for d in test_dates:
        prev = d - pd.Timedelta(days=1)
        # 注意：prev 可能是非交易日，找最近的交易日
        # 简化：直接验证 shift 逻辑
        bar_day = bars[pd.to_datetime(bars["datetime"]).dt.date == d]
        if bar_day.empty:
            continue
        # bar 在 d 日的 regime，应该等于 regime.shift(1) 在 d 日的值
        expected_regime = regime.shift(1).get(d, "mid")
        actual_regime = bar_day.iloc[0]["regime"]
        assert actual_regime == expected_regime, f"{d}: {actual_regime} != {expected_regime}"

        expected_trend = trend.shift(1).get(d, "range")
        actual_trend = bar_day.iloc[0]["trend"]
        assert actual_trend == expected_trend, f"{d}: {actual_trend} != {expected_trend}"

    print("test_no_future_daily_data PASSED")


if __name__ == "__main__":
    test_no_future_daily_data()
