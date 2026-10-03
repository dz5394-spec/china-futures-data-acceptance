"""全品种三年数据下载（2022-07 ~ 2025-12，30分钟+日线）。

从 config/universe.json 取品种清单。缓存自动合并去重，可断点续跑。
凭证：TQ_USER / TQ_PASSWORD 环境变量。
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cta_v1.backtest import load_universe  # noqa: E402
from cta_v1.tq import load_bars  # noqa: E402

START = datetime(2022, 7, 1)
END = datetime(2025, 12, 31, 23, 59, 59)


def main() -> None:
    uni = load_universe(Path(__file__).resolve().parents[1] / "config" / "universe.json")
    print(f"共 {len(uni)} 个品种", flush=True)
    for i, (prod, spec) in enumerate(uni.items(), 1):
        sym = spec["tq"]
        for freq, dur in (("30min", 1800), ("daily", 86400)):
            try:
                df = load_bars(prod, sym, START, END, dur)
                print(f"[{i}/{len(uni)}] {prod} {freq}: {len(df)}行", flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"[{i}/{len(uni)}] {prod} {freq} 失败: {e}", flush=True)


if __name__ == "__main__":
    main()
