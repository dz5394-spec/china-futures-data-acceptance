"""全品种清单 + 从天勤抓取合约乘数/最小变动价位。

输出 universe.json：{product: {tq, exchange, sector, multiplier, tick}}
凭证：TQ_USER / TQ_PASSWORD 环境变量。
"""
import json
import sys
from pathlib import Path

# product: (tq_symbol, exchange, sector)
UNIVERSE = {
    # 上期所 SHFE
    "cu": ("KQ.m@SHFE.cu", "SHFE", "有色"), "al": ("KQ.m@SHFE.al", "SHFE", "有色"),
    "zn": ("KQ.m@SHFE.zn", "SHFE", "有色"), "pb": ("KQ.m@SHFE.pb", "SHFE", "有色"),
    "ni": ("KQ.m@SHFE.ni", "SHFE", "有色"), "sn": ("KQ.m@SHFE.sn", "SHFE", "有色"),
    "ss": ("KQ.m@SHFE.ss", "SHFE", "有色"),
    "au": ("KQ.m@SHFE.au", "SHFE", "贵金属"), "ag": ("KQ.m@SHFE.ag", "SHFE", "贵金属"),
    "rb": ("KQ.m@SHFE.rb", "SHFE", "黑色"), "hc": ("KQ.m@SHFE.hc", "SHFE", "黑色"),
    "fu": ("KQ.m@SHFE.fu", "SHFE", "能源"), "bu": ("KQ.m@SHFE.bu", "SHFE", "能源"),
    "ru": ("KQ.m@SHFE.ru", "SHFE", "化工"), "sp": ("KQ.m@SHFE.sp", "SHFE", "化工"),
    # 大商所 DCE
    "i": ("KQ.m@DCE.i", "DCE", "黑色"), "j": ("KQ.m@DCE.j", "DCE", "黑色"),
    "jm": ("KQ.m@DCE.jm", "DCE", "黑色"),
    "m": ("KQ.m@DCE.m", "DCE", "油脂油料"), "y": ("KQ.m@DCE.y", "DCE", "油脂油料"),
    "p": ("KQ.m@DCE.p", "DCE", "油脂油料"),
    "a": ("KQ.m@DCE.a", "DCE", "油脂油料"), "b": ("KQ.m@DCE.b", "DCE", "油脂油料"),
    "c": ("KQ.m@DCE.c", "DCE", "饲料"), "cs": ("KQ.m@DCE.cs", "DCE", "饲料"),
    "jd": ("KQ.m@DCE.jd", "DCE", "饲料"), "lh": ("KQ.m@DCE.lh", "DCE", "饲料"),
    "v": ("KQ.m@DCE.v", "DCE", "化工"), "pp": ("KQ.m@DCE.pp", "DCE", "化工"),
    "l": ("KQ.m@DCE.l", "DCE", "化工"), "pg": ("KQ.m@DCE.pg", "DCE", "能源"),
    "eb": ("KQ.m@DCE.eb", "DCE", "化工"), "eg": ("KQ.m@DCE.eg", "DCE", "化工"),
    # 郑商所 CZCE
    "CF": ("KQ.m@CZCE.CF", "CZCE", "软商品"), "SR": ("KQ.m@CZCE.SR", "CZCE", "软商品"),
    "CY": ("KQ.m@CZCE.CY", "CZCE", "软商品"),
    "MA": ("KQ.m@CZCE.MA", "CZCE", "化工"), "TA": ("KQ.m@CZCE.TA", "CZCE", "化工"),
    "FG": ("KQ.m@CZCE.FG", "CZCE", "化工"), "SA": ("KQ.m@CZCE.SA", "CZCE", "化工"),
    "PF": ("KQ.m@CZCE.PF", "CZCE", "化工"),
    "RM": ("KQ.m@CZCE.RM", "CZCE", "油脂油料"), "OI": ("KQ.m@CZCE.OI", "CZCE", "油脂油料"),
    "SF": ("KQ.m@CZCE.SF", "CZCE", "软商品"), "SM": ("KQ.m@CZCE.SM", "CZCE", "软商品"),
    # 能源中心 INE
    "sc": ("KQ.m@INE.sc", "INE", "能源"), "lu": ("KQ.m@INE.lu", "INE", "能源"),
    "bc": ("KQ.m@INE.bc", "INE", "有色"), "nr": ("KQ.m@INE.nr", "INE", "能源"),
    # 广期所 GFEX
    "si": ("KQ.m@GFEX.si", "GFEX", "黑色"), "ps": ("KQ.m@GFEX.ps", "GFEX", "化工"),
}

# 保证金率假设（交易所最低标准上浮，公司实际为准；V1 回测假设，待核验）
MARGIN_RATE = {
    "SHFE": 0.10, "DCE": 0.10, "CZCE": 0.10, "INE": 0.10, "GFEX": 0.10,
}


def main() -> None:
    import os
    from tqsdk import TqApi, TqAuth
    user, pwd = os.getenv("TQ_USER"), os.getenv("TQ_PASSWORD")
    out: dict = {}
    missing: list[str] = []
    with TqApi(auth=TqAuth(user, pwd)) as api:
        for prod, (sym, exch, sector) in UNIVERSE.items():
            try:
                q = api.get_quote(sym)
                # 等待报价字段就绪
                for _ in range(100):
                    api.wait_update()
                    if q.volume_multiple and q.price_tick:
                        break
                mult = int(q.volume_multiple) if q.volume_multiple else None
                tick = float(q.price_tick) if q.price_tick else None
            except Exception as e:  # noqa: BLE001
                print(f"{prod} {sym} 失败: {e}", flush=True)
                mult, tick = None, None
            if mult is None or tick is None:
                missing.append(prod)
            out[prod] = {
                "tq": sym, "exchange": exch, "sector": sector,
                "multiplier": mult, "tick": tick,
                "margin_rate": MARGIN_RATE[exch],
                "commission": {"type": "per_lot", "value": 5.0},
                "_spec_verified": mult is not None,
            }
            print(f"{prod}: mult={mult} tick={tick}", flush=True)
    out["_meta"] = {
        "count": len(out) - 1,
        "missing_specs": missing,
        "note": "multiplier/tick 来自天勤实时报价；margin_rate/commission 为假设待核验",
    }
    path = Path(__file__).resolve().parents[1] / "config" / "universe.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"写入 {path}，缺规格: {missing}", flush=True)


if __name__ == "__main__":
    main()
