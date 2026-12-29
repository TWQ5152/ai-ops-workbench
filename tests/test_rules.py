# -*- coding: utf-8 -*-
"""口径规则单测：python -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))

from rules import Config, analyze_station, expected_avg, month_projection, rho_of, spread_need, tier_of  # noqa: E402


class TestRules(unittest.TestCase):
    def setUp(self):
        self.cfg = Config()

    def test_expected_avg_linear(self):
        # 价差扩大 0.10 → 预期单均 + 0.30
        self.assertAlmostEqual(expected_avg(2.0, 0.60, 0.70, self.cfg), 2.30, places=6)
        # 价差缩小 0.10 → 预期单均 − 0.30
        self.assertAlmostEqual(expected_avg(2.0, 0.60, 0.50, self.cfg), 1.70, places=6)

    def test_tier_boundaries(self):
        self.assertEqual(tier_of(-0.20, self.cfg), "red")
        self.assertEqual(tier_of(-0.15001, self.cfg), "red")
        self.assertEqual(tier_of(-0.15, self.cfg), "red")
        self.assertEqual(tier_of(-0.1499, self.cfg), "yellow")
        self.assertEqual(tier_of(-0.08, self.cfg), "yellow")
        self.assertEqual(tier_of(-0.0799, self.cfg), "blue")
        self.assertEqual(tier_of(-0.0001, self.cfg), "blue")
        self.assertEqual(tier_of(0.0, self.cfg), "ok")
        self.assertEqual(tier_of(0.25, self.cfg), "ok")

    def test_rho_requires_structural_band(self):
        # 价差基本没动：不计算达标率（返回 None），避免分母接近 0 时爆表
        self.assertIsNone(rho_of(0.30, 0.02, self.cfg))
        self.assertIsNone(rho_of(0.30, -0.049, self.cfg))
        # 价差扩大 0.10：预期提升 0.30，实际提升 0.24 → ρ = 0.8
        self.assertAlmostEqual(rho_of(0.24, 0.10, self.cfg), 0.8, places=6)

    def test_spread_need_and_levels(self):
        # 差 0.30 元/单 → 价差需提 = 0.30 × 0.7 ÷ 3.0 = 0.07（容易）
        need, lv = spread_need(2.30, 2.00, self.cfg)
        self.assertAlmostEqual(need, 0.07, places=6)
        self.assertEqual(lv, "easy")
        # 差 0.60 → 0.14（可行）
        need, lv = spread_need(2.60, 2.00, self.cfg)
        self.assertAlmostEqual(need, 0.14, places=6)
        self.assertEqual(lv, "ok")
        # 差 1.20 → 0.28（偏难）
        need, lv = spread_need(3.20, 2.00, self.cfg)
        self.assertAlmostEqual(need, 0.28, places=6)
        self.assertEqual(lv, "hard")
        # 已达标 → 无需
        self.assertEqual(spread_need(2.00, 2.10, self.cfg), (0.0, "none"))

    def test_month_projection(self):
        # 前 15 天：日均毛利 100，15 天已实现 1500，剩余 15 天 → 全月 3000
        p = month_projection(avg=1.0, orders=1500, profit=1500, days_elapsed=15, days_in_month=30, last_profit=2800)
        self.assertAlmostEqual(p["projected_profit"], 3000.0, places=6)
        self.assertAlmostEqual(p["month_impact"], 200.0, places=6)
        self.assertAlmostEqual(p["projected_orders"], 3000.0, places=6)

    def test_gap_is_negative_and_not_clipped_by_upside(self):
        base = dict(name="站", region="区", owner="人", orders=2800, profit=2800 * 1.70, liters=75000,
                    spread_days=0.55, last_orders=2800, last_profit=2800 * 2.0, last_avg=2.0,
                    last_spread=0.60, days_elapsed=28, days_in_month=30)
        rec = analyze_station(cfg=self.cfg, **base)
        # 预期 = 2.0 + 3 × (0.55−0.60) = 1.85，实际 1.70，偏差 −8.1% → 黄
        self.assertEqual(rec["tier"], "yellow")
        self.assertLess(rec["gap"], 0)
        # 缺口 = (1.70 − 1.85) × 全月预估订单(2800/28×30 = 3000) = −450
        self.assertAlmostEqual(rec["gap"], -450.0, places=2)

        # 超额站：缺口必须为 0，而不是正数
        base["profit"] = 2800 * 2.10
        rec2 = analyze_station(cfg=self.cfg, **base)
        self.assertEqual(rec2["tier"], "ok")
        self.assertEqual(rec2["gap"], 0.0)

    def test_missing_spread_falls_back_to_last_month(self):
        base = dict(name="站", region="区", owner="人", orders=2800, profit=2800 * 2.0, liters=75000,
                    spread_days=None, last_orders=2800, last_profit=2800 * 2.0, last_avg=2.0,
                    last_spread=0.60, days_elapsed=28, days_in_month=30)
        rec = analyze_station(cfg=self.cfg, **base)
        self.assertAlmostEqual(rec["spread"], 0.60, places=6)
        self.assertAlmostEqual(rec["expected"], 2.0, places=6)
        self.assertEqual(rec["tier"], "ok")
        self.assertIsNone(rec["rho"])


if __name__ == "__main__":
    unittest.main()
