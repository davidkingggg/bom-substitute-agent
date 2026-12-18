import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bom_agent.dataset import load_dataset
from bom_agent.eco import generate_eco
from bom_agent.eprj3 import parse_eprj3
from bom_agent.recalc import buck_inductor, feedback_divider, nearest_e24, rc_cutoff

ROOT = Path(__file__).resolve().parents[1]


class TestRecalc(unittest.TestCase):
    def test_nearest_e24(self):
        self.assertEqual(nearest_e24(10_000), 10_000)
        self.assertEqual(nearest_e24(47_500), 47_000)

    def test_feedback_divider(self):
        d = feedback_divider(5.0, 1.25, 10_000)
        self.assertAlmostEqual(d["r_top_ohm"], 30_000, delta=1)
        self.assertLess(abs(d["error_pct"]), 2)

    def test_rc_and_buck(self):
        self.assertAlmostEqual(rc_cutoff(1592, 100e-9), 1000, delta=5)
        ind = buck_inductor(12, 5, 3, 180_000)
        self.assertGreater(ind["inductance_uh"], 0)
        self.assertGreater(ind["peak_current_a"], 3)


class TestEco(unittest.TestCase):
    def test_sample_eco(self):
        bom = parse_eprj3(ROOT / "examples" / "sample_project")
        report = generate_eco(bom, load_dataset(), "sample")
        self.assertIn("ECO 改版报告", report)
        self.assertIn("LM2596S-5.0", report)      # 停产料被标出
        self.assertIn("替代方案", report)
        self.assertIn("快照", report)              # 数据新鲜度声明


if __name__ == "__main__":
    unittest.main()
