"""ECO 改版报告生成（Markdown）。"""
from __future__ import annotations

from .dataset import Dataset
from .matcher import find_substitutes, needs_substitute
from .models import BomLine
from .recalc import buck_inductor, feedback_divider, ldo_min_output_cap

_COMPAT_LABEL = {
    "pin2pin": "Pin-to-Pin 直接换料",
    "peripheral": "同封装，需改外围/引脚",
    "package": "需改封装（改 PCB）",
}


def _recalc_notes(orig, cand) -> list[str]:
    notes = []
    o, n = orig.params, cand.component.params
    if orig.category == "buck" and n.get("vref_v") and o.get("vref_v") != n.get("vref_v"):
        d = feedback_divider(o.get("vout_v", 5.0), n["vref_v"])
        notes.append(
            f"反馈分压重算：Vref {o.get('vref_v')}→{n['vref_v']}V，"
            f"Rtop 取 E24 {d['r_top_e24_ohm']:.0f}Ω / Rbottom {d['r_bottom_ohm']:.0f}Ω，"
            f"实际输出 {d['vout_actual_v']}V（误差 {d['error_pct']}%）")
    if orig.category == "buck" and n.get("fsw_khz") and o.get("fsw_khz") != n.get("fsw_khz"):
        ind = buck_inductor(12.0, o.get("vout_v", 5.0), o.get("iout_max_a", 3),
                            n["fsw_khz"] * 1000)
        notes.append(
            f"开关频率 {o.get('fsw_khz')}→{n['fsw_khz']}kHz，电感估算 {ind['inductance_uh']}µH"
            f"（12V 输入、纹波比 0.3），峰值电流 {ind['peak_current_a']}A")
    if orig.category == "ldo":
        cap = ldo_min_output_cap(n.get("dropout_mv", 0), n.get("iout_max_ma", 0))
        notes.append(f"输出电容下限约 {cap['min_cap_uf']}µF（{cap['note']}）")
    return notes


def generate_eco(bom: list[BomLine], ds: Dataset, project_name: str = "") -> str:
    age = ds.age_days()
    lines = [
        f"# ECO 改版报告{('：' + project_name) if project_name else ''}",
        "",
        f"- 数据集快照：v{ds.version}，{ds.snapshot_date}（{age} 天前）"
        + ("，⚠️ 已超 90 天，建议更新快照" if age > 90 else ""),
        "- 库存/价格为快照参考，非实时；定版前复核数据手册与渠道。",
        "",
        "## BOM 扫描结果",
        "",
        "| 位号 | 型号 | 封装 | 数量 | 判定 |",
        "|---|---|---|---|---|",
    ]
    flagged = []
    for ln in bom:
        comp = ds.find(ln.mpn)
        if comp is None:
            verdict = "数据集未收录，跳过"
        else:
            reasons = needs_substitute(comp)
            verdict = "；".join(reasons) if reasons else "正常"
            if reasons:
                flagged.append((ln, comp, reasons))
        lines.append(f"| {ln.designator} | {ln.mpn} | {ln.package} | {ln.quantity} | {verdict} |")

    lines += ["", "## 替代方案", ""]
    if not flagged:
        lines.append("本次扫描未发现停产/高价/高功耗器件，无需 ECO。")
    for ln, comp, reasons in flagged:
        lines.append(f"### {ln.designator} {comp.mpn}（{comp.package}）")
        lines.append(f"- 触发原因：{'；'.join(reasons)}")
        cands = find_substitutes(comp, ds)
        if not cands:
            lines.append("- 数据集内无满足硬约束的替代候选，需扩充数据集或人工选型。")
        for i, c in enumerate(cands, 1):
            lines.append(
                f"- 候选{i}：**{c.component.mpn}**（{c.component.manufacturer}，"
                f"{c.component.package}）评分 {c.score:.0f}，{_COMPAT_LABEL[c.compat]}")
            if c.reasons:
                lines.append(f"  - 理由：{'；'.join(c.reasons)}")
            for w in c.warnings:
                lines.append(f"  - ⚠️ {w}")
            for note in _recalc_notes(comp, c):
                lines.append(f"  - 外围重算：{note}")
            if c.component.notes:
                lines.append(f"  - 备注：{c.component.notes}")
        lines.append("")
    lines += [
        "## 说明",
        "",
        "- 兼容分级：Pin-to-Pin 可直接换料；同封装需改外围须核对引脚表；需改封装涉及 PCB 改版。",
        "- 本报告为工程辅助，替代定版须工程师复核最新版数据手册。",
    ]
    return "\n".join(lines) + "\n"
