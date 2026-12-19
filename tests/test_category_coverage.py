"""8 类器件各至少 1 个替代场景的硬约束断言（v0.2 计划条目 3）。

每类选一颗原器件，断言：
1. 全部候选满足该类硬约束（封装兼容分级、额定值、关键参数），
   且不含停产料、不含原器件本身、类别一致；
2. 具体型号的纳入/排除符合预期（含边界值与「无合格候选时不放宽约束」）。
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bom_agent.dataset import load_dataset
from bom_agent.matcher import find_substitutes

ALL = 100  # 取全部候选而非 top-3，逐一核硬约束

# 每类硬约束判定所需的参数键，数据集扩充时缺键即在此暴露
REQUIRED_PARAMS = {
    "ldo": {"vout_v", "iout_max_ma", "vin_max_v"},
    "buck": {"iout_max_a", "vin_max_v"},
    "opamp": {"channels", "gbw_mhz", "vos_uv", "supply_max_v"},
    "mcu": {"flash_kb", "ram_kb"},
    "mosfet_n": {"vds_v", "id_a"},
    "diode": {"vr_v", "if_a"},
    "rs485": {"data_rate_mbps", "supply_v"},
    "flash": {"capacity_mbit"},
}


def hard_ok(orig, cand) -> bool:
    """与 matcher._hard_filter 对应的独立复核（测试侧重写，避免同错）。"""
    o, n, cat = orig.params, cand.params, orig.category
    if cat == "ldo":
        return (abs(n["vout_v"] - o["vout_v"]) <= 0.05
                and n["iout_max_ma"] >= o["iout_max_ma"] * 0.8)
    if cat == "buck":
        return (n["iout_max_a"] >= o["iout_max_a"]
                and n["vin_max_v"] >= o["vin_max_v"] * 0.8)
    if cat == "opamp":
        return (n["channels"] == o["channels"]
                and n["gbw_mhz"] >= o["gbw_mhz"] * 0.8
                and n["vos_uv"] <= max(o["vos_uv"] * 4, 100))
    if cat == "mcu":
        return n["flash_kb"] >= o["flash_kb"] and n["ram_kb"] >= o["ram_kb"]
    if cat == "mosfet_n":
        return n["vds_v"] >= o["vds_v"] and n["id_a"] >= o["id_a"]
    if cat == "diode":
        return n["vr_v"] >= o["vr_v"] and n["if_a"] >= o["if_a"]
    if cat == "rs485":
        return n["data_rate_mbps"] >= o["data_rate_mbps"] * 0.5
    if cat == "flash":
        return n["capacity_mbit"] >= o["capacity_mbit"]
    raise AssertionError(f"未知类别 {cat}")


class TestCategoryCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = load_dataset()

    def candidates(self, mpn):
        orig = self.ds.find(mpn)
        self.assertIsNotNone(orig, f"数据集缺 {mpn}")
        return orig, find_substitutes(orig, self.ds, top_n=ALL)

    def assert_all_hard_ok(self, orig, cands):
        for c in cands:
            comp = c.component
            self.assertEqual(comp.category, orig.category)
            self.assertNotEqual(comp.mpn, orig.mpn)
            self.assertNotEqual(comp.lifecycle, "eol",
                                f"{comp.mpn} 是停产料不应作候选")
            self.assertTrue(hard_ok(orig, comp),
                            f"{orig.mpn} -> {comp.mpn} 违反硬约束")
            if c.compat == "pin2pin":
                self.assertEqual(comp.package, orig.package)
                self.assertEqual(comp.pinout, orig.pinout)

    def test_dataset_covers_8_categories_with_required_params(self):
        cats = {}
        for comp in self.ds.components:
            cats.setdefault(comp.category, []).append(comp)
            self.assertTrue(REQUIRED_PARAMS[comp.category] <= comp.params.keys(),
                            f"{comp.mpn} 缺硬约束参数键")
        self.assertEqual(set(cats), set(REQUIRED_PARAMS))
        for cat, comps in cats.items():
            self.assertGreaterEqual(len(comps), 4, f"{cat} 样本过少")
        mpns = [c.mpn for c in self.ds.components]
        self.assertEqual(len(mpns), len(set(mpns)), "MPN 重复")

    def test_ldo_scenario(self):
        orig, cands = self.candidates("AMS1117-3.3")  # 3.3V/1000mA
        self.assert_all_hard_ok(orig, cands)
        mpns = [c.component.mpn for c in cands]
        self.assertIn("TLV1117-33CDCYR", mpns)      # 800mA = 0.8 倍边界，纳入
        self.assertNotIn("ME6211C33M5G", mpns)      # 500mA 不足，排除

    def test_buck_scenario(self):
        orig, cands = self.candidates("LM2596S-5.0")  # 停产，3A/40V
        self.assert_all_hard_ok(orig, cands)
        mpns = [c.component.mpn for c in cands]
        self.assertIn("XL4015E1", mpns)
        self.assertNotIn("SY8089AAAC", mpns)        # 2A < 3A，排除

    def test_opamp_scenario(self):
        orig, cands = self.candidates("LM358DR")    # 双通道/1MHz
        self.assert_all_hard_ok(orig, cands)
        mpns = [c.component.mpn for c in cands]
        self.assertIn("GS8552-TR", mpns)            # 双通道且失调更低
        self.assertNotIn("OP07CDR", mpns)           # 单通道，排除
        self.assertNotIn("GS8551-TR", mpns)         # 单通道，排除

    def test_mcu_scenario(self):
        orig, cands = self.candidates("STM32F103C8T6")  # 64KB Flash/20KB RAM
        self.assert_all_hard_ok(orig, cands)
        by_mpn = {c.component.mpn: c for c in cands}
        self.assertEqual(by_mpn["GD32F103C8T6"].compat, "pin2pin")
        self.assertNotIn("STM32F030C8T6", by_mpn)  # RAM 8KB < 20KB，排除

    def test_mosfet_scenario(self):
        orig, cands = self.candidates("SI2302DS-T1-GE3")  # 20V/2.8A
        self.assert_all_hard_ok(orig, cands)
        mpns = [c.component.mpn for c in cands]
        self.assertIn("AO3400A", mpns)              # 30V/5.7A，全面覆盖
        self.assertNotIn("2N7002", mpns)            # 耐压够但电流 0.3A，排除
        # 无合格候选时返回空，不放宽硬约束凑数
        _, none_cands = self.candidates("AO3400A")  # 30V/5.7A 为本类最高
        self.assertEqual(none_cands, [])

    def test_diode_scenario(self):
        orig, cands = self.candidates("SS34")       # 40V/3A 肖特基
        self.assert_all_hard_ok(orig, cands)
        mpns = [c.component.mpn for c in cands]
        self.assertIn("SS54", mpns)                 # 40V/5A
        self.assertNotIn("SS14", mpns)              # 1A < 3A，排除
        self.assertNotIn("B5819W", mpns)            # 1A < 3A，排除

    def test_rs485_scenario(self):
        orig, cands = self.candidates("MAX485ESA")  # 2.5Mbps/5V
        self.assert_all_hard_ok(orig, cands)
        by_mpn = {c.component.mpn: c for c in cands}
        self.assertIn("SN75176BDR", by_mpn)         # 同 5V 供电
        self.assertNotIn("SIT3088EESA", by_mpn)     # 0.5Mbps < 1.25，排除
        # 3.3V 候选可纳入但必须带供电警告
        self.assertTrue(any("供电" in w for w in by_mpn["SP3485EN-L/TR"].warnings))
        self.assertFalse(any("供电" in w for w in by_mpn["SN75176BDR"].warnings))

    def test_flash_scenario(self):
        orig, cands = self.candidates("W25Q64JVSSIQ")  # 64Mbit SPI
        self.assert_all_hard_ok(orig, cands)
        by_mpn = {c.component.mpn: c for c in cands}
        self.assertEqual(by_mpn["GD25Q64CSIG"].compat, "pin2pin")
        self.assertIn("W25Q128JVSIQ", by_mpn)       # 容量更大可向下替代
        # 反向：128Mbit 无更大容量候选，返回空
        _, none_cands = self.candidates("W25Q128JVSIQ")
        self.assertEqual(none_cands, [])


if __name__ == "__main__":
    unittest.main()
