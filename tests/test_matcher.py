import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bom_agent.dataset import load_dataset
from bom_agent.matcher import find_substitutes, needs_substitute


class TestMatcher(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = load_dataset()

    def test_dataset_size(self):
        self.assertGreaterEqual(len(self.ds.components), 40)

    def test_eol_trigger_and_substitute(self):
        orig = self.ds.find("LM2596S-5.0")
        self.assertTrue(any("停产" in r for r in needs_substitute(orig)))
        cands = find_substitutes(orig, self.ds)
        self.assertTrue(cands)
        # 候选不能是停产料，电流额定须满足
        for c in cands:
            self.assertNotEqual(c.component.lifecycle, "eol")
            self.assertGreaterEqual(c.component.params["iout_max_a"], 3)
        # 同封装 XL4015 应在候选中
        self.assertIn("XL4015E1", [c.component.mpn for c in cands])

    def test_ldo_high_dropout(self):
        orig = self.ds.find("AMS1117-3.3")
        self.assertTrue(needs_substitute(orig))
        cands = find_substitutes(orig, self.ds)
        self.assertTrue(cands)
        for c in cands:
            self.assertAlmostEqual(c.component.params["vout_v"], 3.3, places=1)

    def test_pin2pin_mcu(self):
        orig = self.ds.find("STM32F103C8T6")
        cands = find_substitutes(orig, self.ds)
        pin2pin = [c for c in cands if c.compat == "pin2pin"]
        self.assertTrue(pin2pin)


if __name__ == "__main__":
    unittest.main()
