"""外围参数重算：换料后分压/滤波/电感等改值计算。

全部为确定性公式，输出带 E24 标准值靠拢，供 ECO 报告引用。
"""
from __future__ import annotations

import math

_E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0,
        3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]


def nearest_e24(value: float) -> float:
    """靠拢到最近的 E24 标准值。"""
    if value <= 0:
        raise ValueError("value 必须为正")
    decade = 10 ** math.floor(math.log10(value))
    cands = [e * decade for e in _E24] + [10 * decade]
    return min(cands, key=lambda c: abs(c - value))


def feedback_divider(vout_v: float, vref_v: float, r_bottom_ohm: float = 10_000) -> dict:
    """Buck/LDO 可调输出反馈分压：Vout = Vref*(1+Rtop/Rbottom)。"""
    if vout_v <= vref_v:
        raise ValueError("Vout 必须大于 Vref")
    r_top = r_bottom_ohm * (vout_v / vref_v - 1)
    r_top_std = nearest_e24(r_top)
    vout_actual = vref_v * (1 + r_top_std / r_bottom_ohm)
    return {
        "r_top_ohm": r_top, "r_top_e24_ohm": r_top_std,
        "r_bottom_ohm": r_bottom_ohm, "vout_actual_v": round(vout_actual, 3),
        "error_pct": round((vout_actual - vout_v) / vout_v * 100, 2),
    }


def rc_cutoff(r_ohm: float, c_farad: float) -> float:
    """RC 低通截止频率 Hz。"""
    return 1.0 / (2 * math.pi * r_ohm * c_farad)


def rc_for_cutoff(fc_hz: float, c_farad: float = 100e-9) -> dict:
    """给定截止频率与电容，反算电阻并靠拢 E24。"""
    r = 1.0 / (2 * math.pi * fc_hz * c_farad)
    r_std = nearest_e24(r)
    return {"r_ohm": r, "r_e24_ohm": r_std, "fc_actual_hz": round(rc_cutoff(r_std, c_farad), 1)}


def buck_inductor(vin_v: float, vout_v: float, iout_a: float,
                  fsw_hz: float, ripple_ratio: float = 0.3) -> dict:
    """Buck 电感估算：L = Vout*(1-Vout/Vin)/(fsw*ΔI)，ΔI=ripple_ratio*Iout。"""
    if not (0 < vout_v < vin_v):
        raise ValueError("须 0 < Vout < Vin")
    di = ripple_ratio * iout_a
    inductance = vout_v * (1 - vout_v / vin_v) / (fsw_hz * di)
    return {"inductance_uh": round(inductance * 1e6, 2),
            "ripple_a": round(di, 3),
            "peak_current_a": round(iout_a + di / 2, 3)}


def ldo_min_output_cap(dropout_mv: float, iout_ma: float) -> dict:
    """LDO 输出电容下限粗估（经验规则，定版以数据手册为准）。"""
    # 压差越大/电流越大，环路对输出电容越敏感；给保守下限
    base = 1.0 if dropout_mv <= 300 else 10.0
    if iout_ma > 500:
        base = max(base, 10.0)
    return {"min_cap_uf": base, "note": "经验下限，须按替代器件数据手册 ESR/容值范围复核"}
