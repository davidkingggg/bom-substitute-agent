"""核心数据模型。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class BomLine:
    """BOM 一行：一个位号（或合并后的同型号组）。"""

    designator: str            # 位号，如 U1
    mpn: str                   # 厂家型号
    package: str = ""          # 封装，如 SOT-23-5
    value: str = ""            # 标称值/描述
    quantity: int = 1
    lcsc_code: str = ""        # 立创编号（Cxxxx），可空
    attrs: dict = field(default_factory=dict)  # 工程文件中的原始属性


@dataclass
class Component:
    """参数数据集中的一颗器件。"""

    mpn: str
    category: str              # ldo / buck / opamp / mcu / mosfet_n / diode / rs485 / flash
    package: str
    manufacturer: str = ""
    lifecycle: str = "active"  # active / nrnd / eol（停产）
    price_tier: str = ""       # 参考价格档：low/mid/high（快照，非实时）
    pinout: str = ""           # 引脚定义标识，同封装同 pinout 才可能 Pin-to-Pin
    params: dict = field(default_factory=dict)  # 类别相关的电气参数
    notes: str = ""
    source: str = ""           # 参数来源标注（v0.2 起新增条目必填，见 data/SOURCES.md）


@dataclass
class Candidate:
    """一个替代候选及其判定。"""

    component: Component
    score: float               # 0-100
    compat: str                # pin2pin / peripheral / package
    reasons: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
