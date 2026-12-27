import unittest
from custom_components.edp_solar.trapezoidal_riemann_sum import TrapezoidalRiemannSum

class TestRiemannSumBehavior(unittest.TestCase):
    def test_riemann_sum_continuous_stale_anchor(self):
        r = TrapezoidalRiemannSum()
        t0 = 1000.0
        r.add_point(t0, 100)
        self.assertEqual(r.get_sum(), 0.0)

        # 10s later: 100W
        t1 = 1010.0
        r.add_point(t1, 100)
        self.assertEqual(r.get_sum(), 1000.0)

        # Meter goes offline. Watchdog triggers at t2 = 1055.0 and sets to 0
        t2 = 1055.0
        r.add_point(t2, 0)
        # Area = 1000 + 0.5 * (100 + 0) * 45 = 1000 + 2250 = 3250
        self.assertEqual(r.get_sum(), 3250.0)

        # While offline, periodic check keeps anchoring the 0 point every 10s up to 8245:
        for t in range(1065, 8246, 10):
            r.add_point(t, 0)
            self.assertEqual(r.get_sum(), 3250.0)

        # Meter recovers at t = 8250 (5 seconds after last 0 anchor at 8245) with 150W:
        t_recover = 8250.0
        r.add_point(t_recover, 150)
        # Delta t is only 5s: Area = 0.5 * (0 + 150) * 5 = 375 Ws
        expected_total = 3250.0 + 375.0
        self.assertEqual(r.get_sum(), expected_total)

    def test_max_interval_skips_gap_without_anchors(self):
        r = TrapezoidalRiemannSum()
        r.add_point(1000.0, 100)
        r.add_point(1010.0, 100)
        self.assertEqual(r.get_sum(), 1000.0)

        # Uncontrolled gap of 2 hours without any points:
        r.add_point(8210.0, 150, max_interval=90.0)
        # Because gap (7200s) > max_interval (90s), gap is ignored
        self.assertEqual(r.get_sum(), 1000.0)

        # Next normal point 10s later:
        r.add_point(8220.0, 150, max_interval=90.0)
        # Area = 0.5 * (150 + 150) * 10 = 1500 Ws -> Total = 2500 Ws
        self.assertEqual(r.get_sum(), 2500.0)

if __name__ == "__main__":
    unittest.main()
