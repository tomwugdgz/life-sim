# -*- coding: utf-8 -*-
import unittest
from datetime import datetime, timedelta

from life_sim.bazi import (build_chart, day_index, jiazi, jie_time, next_jie,
                           prev_jie, sun_apparent_longitude, to_jd, year_ganzhi)


class TestBazi(unittest.TestCase):
    def test_day_anchor_1949(self):
        self.assertEqual(jiazi(day_index(datetime(1949, 10, 1))), "甲子")

    def test_day_anchor_2000(self):
        self.assertEqual(jiazi(day_index(datetime(2000, 1, 1))), "戊午")

    def test_day_continuity(self):
        d = datetime(1987, 3, 14)
        for i in range(400):
            self.assertEqual(jiazi(day_index(d + timedelta(days=i))),
                             jiazi(day_index(d) + i))

    def test_year_ganzhi(self):
        self.assertEqual(year_ganzhi(2024), "甲辰")
        self.assertEqual(year_ganzhi(2000), "庚辰")
        self.assertEqual(year_ganzhi(1999), "己卯")

    def test_full_chart_2000_01_01_noon(self):
        """外部核验：万年历载 2000-01-01 为己卯年丙子月戊午日，午时为戊午时。"""
        c = build_chart(datetime(2000, 1, 1, 12, 0), "male")
        self.assertEqual(c.year_pillar.name, "己卯")
        self.assertEqual(c.month_pillar.name, "丙子")
        self.assertEqual(c.day_pillar.name, "戊午")
        self.assertEqual(c.hour_pillar.name, "戊午")
        self.assertEqual(c.day_master, "戊")
        self.assertEqual(c.ten_gods["year"], "劫财")   # 己土同我，阴阳异
        self.assertEqual(c.ten_gods["month"], "偏印")  # 丙火生我，阴阳同
        self.assertEqual(c.ten_gods["hour"], "比肩")

    def test_lichun_2024_time(self):
        """外部核验：新华社载 2024 年立春为 2 月 4 日 16 时 27 分。"""
        lc = jie_time(2024, 0)
        self.assertEqual((lc.year, lc.month, lc.day), (2024, 2, 4))
        self.assertLess(abs((lc - datetime(2024, 2, 4, 16, 27)).total_seconds()), 1200)

    def test_lichun_boundary(self):
        before = build_chart(datetime(2024, 2, 1, 12, 0), "female")
        after = build_chart(datetime(2024, 3, 1, 12, 0), "female")
        self.assertEqual(before.year_pillar.name, "癸卯")
        self.assertEqual(after.year_pillar.name, "甲辰")

    def test_night_zishi(self):
        """外部核验：万年历载 2000-01-01 23 时为甲子时（按次日日柱）。"""
        b = build_chart(datetime(2000, 1, 1, 23, 30), "male")
        self.assertEqual(b.day_pillar.name, "己未")
        self.assertEqual(b.hour_pillar.name, "甲子")

    def test_hour_unknown(self):
        c = build_chart(datetime(1990, 5, 15), "male", hour_unknown=True)
        self.assertIsNone(c.hour_pillar)
        self.assertTrue(c.hour_unknown)

    def test_power_sums_to_one(self):
        c = build_chart(datetime(1990, 5, 15, 9, 0), "female")
        self.assertAlmostEqual(sum(c.wuxing_power.values()), 1.0, places=2)

    def test_luck_direction(self):
        m = build_chart(datetime(2024, 6, 1, 9, 0), "male")   # 甲辰阳年男命顺排
        self.assertEqual(m.luck_direction, "顺排")
        f = build_chart(datetime(2024, 6, 1, 9, 0), "female")
        self.assertEqual(f.luck_direction, "逆排")

    def test_luck_at_age(self):
        c = build_chart(datetime(1990, 5, 15, 9, 0), "male")
        self.assertEqual(c.luck_at(0), c.month_pillar.name)
        self.assertIn(c.luck_at(40), [p["ganzhi"] for p in c.luck_pillars])

    def test_solar_longitude_range(self):
        for m in range(1, 13):
            lam = sun_apparent_longitude(to_jd(datetime(2024, m, 15, 12, 0)))
            self.assertTrue(0 <= lam < 360)

    def test_jie_order(self):
        t1, n1, _ = next_jie(datetime(2024, 2, 5))
        t0, n0, _ = prev_jie(datetime(2024, 2, 5))
        self.assertLess(t0, datetime(2024, 2, 5))
        self.assertGreater(t1, datetime(2024, 2, 5))
        self.assertEqual(n0, "立春")
        self.assertEqual(n1, "惊蛰")


if __name__ == "__main__":
    unittest.main()
