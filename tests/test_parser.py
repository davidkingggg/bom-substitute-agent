import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bom_agent.eprj3 import load_bom, parse_eprj3

ROOT = Path(__file__).resolve().parents[1]


class TestEprj3Parser(unittest.TestCase):
    def test_sample_project(self):
        bom = parse_eprj3(ROOT / "examples" / "sample_project")
        mpns = {ln.mpn: ln for ln in bom}
        self.assertIn("STM32F103C8T6", mpns)
        self.assertIn("AMS1117-3.3", mpns)
        self.assertEqual(mpns["AMS1117-3.3"].package, "SOT-223")
        # 同型号电阻合并计数
        self.assertEqual(mpns["RC0603FR-0710KL"].quantity, 2)
        self.assertIn("R1", mpns["RC0603FR-0710KL"].designator)
        # 非 COMPONENT 记录不进 BOM
        self.assertEqual(len(bom), 8)

    def test_load_bom_dispatch(self):
        bom = load_bom(ROOT / "examples" / "sample_project")
        self.assertTrue(all(ln.mpn for ln in bom))


if __name__ == "__main__":
    unittest.main()
