"""嘉立创 EDA 专业版 .eprj3 工程解析。

.eprj3 是文件夹化工程：根目录有 .eprj3 索引文件，原理图在 sch/*.esch2，
均为 JSON 记录流（每行一条 JSON，type 字段区分 DOCHEAD/META/COMPONENT/...）。
本解析器只依赖文本格式，不需要 EDA 客户端常驻，CI 可测。

同时支持 CSV / JSON 形式的 BOM 导入，便于没有工程文件时使用。
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .models import BomLine

# COMPONENT 记录里可能出现的属性键（不同版本/导出方式键名不一，做归一化映射）
_MPN_KEYS = ("mpn", "MPN", "manufacturerPart", "Manufacturer Part", "型号", "partNumber")
_PKG_KEYS = ("package", "Package", "footprint", "Footprint", "封装")
_DES_KEYS = ("designator", "Designator", "位号", "ref")
_VAL_KEYS = ("value", "Value", "值", "comment", "Comment")
_LCSC_KEYS = ("lcsc", "LCSC", "supplierPart", "立创编号", "jlcpcbPart")


def _pick(attrs: dict, keys) -> str:
    for k in keys:
        v = attrs.get(k)
        if v:
            return str(v).strip()
    return ""


def _iter_records(path: Path):
    """逐行读 JSON 记录流；容忍整文件为 JSON 数组/对象的情况。"""
    text = path.read_text(encoding="utf-8", errors="ignore").strip()
    if not text:
        return
    if text.startswith("["):
        for rec in json.loads(text):
            yield rec
        return
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            continue  # 跳过非 JSON 行（注释/分隔符）


def _component_to_bomline(rec: dict) -> BomLine | None:
    attrs = {}
    # 属性可能平铺在记录上，也可能嵌套在 attrs/attributes/properties 里
    for nest in ("attrs", "attributes", "properties", "customAttrs"):
        if isinstance(rec.get(nest), dict):
            attrs.update(rec[nest])
    for k, v in rec.items():
        if k not in ("type",) and not isinstance(v, (dict, list)):
            attrs.setdefault(k, v)
    mpn = _pick(attrs, _MPN_KEYS)
    designator = _pick(attrs, _DES_KEYS)
    if not mpn and not designator:
        return None
    return BomLine(
        designator=designator or "?",
        mpn=mpn,
        package=_pick(attrs, _PKG_KEYS),
        value=_pick(attrs, _VAL_KEYS),
        lcsc_code=_pick(attrs, _LCSC_KEYS),
        attrs=attrs,
    )


def parse_eprj3(project_dir: str | Path) -> list[BomLine]:
    """解析 .eprj3 工程文件夹，返回 BOM 行列表（同型号同封装合并计数）。"""
    root = Path(project_dir)
    if root.is_file():  # 直接给 .esch2 文件也接受
        files = [root]
    else:
        files = sorted(root.rglob("*.esch2")) or sorted(root.rglob("*.json"))
    if not files:
        raise FileNotFoundError(f"在 {root} 下未找到 .esch2 原理图文件")

    lines: list[BomLine] = []
    for f in files:
        for rec in _iter_records(f):
            if not isinstance(rec, dict):
                continue
            if str(rec.get("type", "")).upper() != "COMPONENT":
                continue
            line = _component_to_bomline(rec)
            if line:
                lines.append(line)
    return _merge(lines)


def _merge(lines: list[BomLine]) -> list[BomLine]:
    merged: dict[tuple, BomLine] = {}
    for ln in lines:
        key = (ln.mpn, ln.package)
        if key in merged:
            m = merged[key]
            m.quantity += 1
            if ln.designator not in m.designator.split(","):
                m.designator += f",{ln.designator}"
        else:
            merged[key] = BomLine(**{**ln.__dict__})
    return list(merged.values())


def parse_bom_csv(path: str | Path) -> list[BomLine]:
    """CSV BOM 导入：列名容忍中英文（位号/型号/封装/数量 等）。"""
    rows = list(csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines()))
    lines = []
    for r in rows:
        attrs = {k.strip(): (v or "").strip() for k, v in r.items() if k}
        mpn = _pick(attrs, _MPN_KEYS)
        if not mpn:
            continue
        qty = attrs.get("quantity") or attrs.get("Quantity") or attrs.get("数量") or "1"
        lines.append(BomLine(
            designator=_pick(attrs, _DES_KEYS) or "?",
            mpn=mpn,
            package=_pick(attrs, _PKG_KEYS),
            value=_pick(attrs, _VAL_KEYS),
            quantity=int(float(qty)) if qty.replace(".", "", 1).isdigit() else 1,
            lcsc_code=_pick(attrs, _LCSC_KEYS),
            attrs=attrs,
        ))
    return lines


def load_bom(path: str | Path) -> list[BomLine]:
    """按路径类型自动选择解析器：文件夹/.esch2 → eprj3，.csv → CSV。"""
    p = Path(path)
    if p.suffix.lower() == ".csv":
        return parse_bom_csv(p)
    return parse_eprj3(p)
