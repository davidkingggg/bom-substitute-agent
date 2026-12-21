"""替代匹配引擎：硬约束过滤 + 加权评分 + 兼容分级。

只依赖参数级数据（封装/引脚/额定值/关键参数），不依赖实时库存价格——
这是数据时效对策的核心（见 data/SOURCES.md）。LLM 解读层在此结果之上
生成替代理由与风险说明（llm.py），不参与硬约束判定，避免幻觉选型。
"""
from __future__ import annotations

from .dataset import Dataset
from .models import Candidate, Component

_PRICE_SCORE = {"low": 20, "mid": 10, "high": 0}


def needs_substitute(c: Component) -> list[str]:
    """判断一颗料是否值得找替代，返回触发原因（空列表=无需）。"""
    reasons = []
    if c.lifecycle == "eol":
        reasons.append("已停产（EOL），断供风险")
    elif c.lifecycle == "nrnd":
        reasons.append("不推荐新设计（NRND）")
    if c.price_tier == "high":
        reasons.append("价格档高，降本空间")
    if c.category == "ldo" and c.params.get("dropout_mv", 0) > 800:
        reasons.append(f"压差大（{c.params['dropout_mv']}mV），效率/发热差")
    if c.category == "ldo" and c.params.get("iq_ua", 0) > 1000:
        reasons.append(f"静态电流大（{c.params['iq_ua']}µA）")
    return reasons


def _hard_filter(orig: Component, cand: Component) -> list[str] | None:
    """硬约束：不满足直接淘汰；满足返回警告列表。"""
    if cand.category != orig.category or cand.mpn == orig.mpn:
        return None
    if cand.lifecycle == "eol":
        return None  # 不能拿停产料替代停产料
    o, n, warn = orig.params, cand.params, []
    cat = orig.category
    if cat == "ldo":
        if abs(n.get("vout_v", 0) - o.get("vout_v", 0)) > 0.05:
            return None
        if n.get("iout_max_ma", 0) < o.get("iout_max_ma", 0) * 0.8:
            return None
        if n.get("vin_max_v", 0) < o.get("vin_max_v", 0):
            warn.append(f"输入耐压 {n['vin_max_v']}V < 原 {o['vin_max_v']}V，确认输入电压范围")
    elif cat == "buck":
        if n.get("iout_max_a", 0) < o.get("iout_max_a", 0):
            return None
        if n.get("vin_max_v", 0) < o.get("vin_max_v", 0) * 0.8:
            return None
        if n.get("vin_max_v", 0) < o.get("vin_max_v", 0):
            warn.append(f"输入耐压 {n['vin_max_v']}V < 原 {o['vin_max_v']}V")
    elif cat == "opamp":
        if n.get("channels") != o.get("channels"):
            return None
        if n.get("gbw_mhz", 0) < o.get("gbw_mhz", 0) * 0.8:
            return None
        if n.get("vos_uv", 1e9) > max(o.get("vos_uv", 0) * 4, 100):
            return None
        if n.get("supply_max_v", 0) < o.get("supply_max_v", 0):
            warn.append(f"供电上限 {n['supply_max_v']}V < 原 {o['supply_max_v']}V，确认电源轨")
    elif cat == "mcu":
        if n.get("flash_kb", 0) < o.get("flash_kb", 0) or n.get("ram_kb", 0) < o.get("ram_kb", 0):
            return None
        warn.append("MCU 替代需复核外设时序/烧录方式/固件兼容")
    elif cat == "mosfet_n":
        if n.get("vds_v", 0) < o.get("vds_v", 0) or n.get("id_a", 0) < o.get("id_a", 0):
            return None
    elif cat == "diode":
        if n.get("vr_v", 0) < o.get("vr_v", 0) or n.get("if_a", 0) < o.get("if_a", 0):
            return None
    elif cat == "rs485":
        if n.get("data_rate_mbps", 0) < o.get("data_rate_mbps", 0) * 0.5:
            return None
        # 宽压供电器件（如 SIT3088E 3.0–5.5V）落在原电源轨内不误报
        lo, hi = n.get("supply_min_v"), n.get("supply_max_v")
        if lo is not None and hi is not None and lo <= o.get("supply_v", 0) <= hi:
            pass
        elif n.get("supply_v") != o.get("supply_v"):
            warn.append(f"供电 {n['supply_v']}V ≠ 原 {o['supply_v']}V，需改电源轨")
    elif cat == "flash":
        if n.get("capacity_mbit", 0) < o.get("capacity_mbit", 0):
            return None
        warn.append("复核指令集/ID 兼容与驱动")
    return warn


def _score(orig: Component, cand: Component) -> tuple[float, list[str]]:
    score, reasons = 40.0, []
    if cand.package == orig.package:
        score += 20
        reasons.append("同封装")
    if cand.pinout and cand.pinout == orig.pinout:
        score += 15
        reasons.append("引脚定义一致")
    score += _PRICE_SCORE.get(cand.price_tier, 5)
    if cand.price_tier == "low" and orig.price_tier != "low":
        reasons.append("价格档更低")
    o, n = orig.params, cand.params
    if orig.category == "ldo":
        if n.get("dropout_mv", 9999) < o.get("dropout_mv", 0):
            score += 10
            reasons.append(f"压差 {o['dropout_mv']}→{n['dropout_mv']}mV")
        if n.get("iq_ua", 99999) < o.get("iq_ua", 0):
            score += 5
            reasons.append("静态电流更低")
    if orig.category == "opamp" and n.get("vos_uv", 1e9) < o.get("vos_uv", 0):
        score += 10
        reasons.append(f"失调电压 {o['vos_uv']}→{n['vos_uv']}µV")
    if cand.lifecycle == "active":
        score += 5
    elif cand.lifecycle == "nrnd":
        score -= 10
        reasons.append("注意：候选为 NRND，仅作过渡")
    return min(score, 100.0), reasons


def _compat(orig: Component, cand: Component) -> str:
    if cand.package == orig.package and cand.pinout == orig.pinout:
        return "pin2pin"        # 直接换料
    if cand.package == orig.package:
        return "peripheral"     # 同封装，引脚/外围需改
    return "package"            # 需改封装/PCB


def find_substitutes(orig: Component, ds: Dataset, top_n: int = 3) -> list[Candidate]:
    out = []
    for cand in ds.components:
        warn = _hard_filter(orig, cand)
        if warn is None:
            continue
        score, reasons = _score(orig, cand)
        out.append(Candidate(cand, score, _compat(orig, cand), reasons, warn))
    out.sort(key=lambda c: -c.score)
    return out[:top_n]
