# -*- coding: utf-8 -*-
import unittest
from collections import Counter

from life_sim.cities import CityLibrary
from life_sim.engine import Life, RulePolicy, create_person, edu_label
from life_sim.exams import (calibrated_threshold, college_line_rate, senior_rate,
                            threshold, undergrad_rate)
from life_sim.fortune import year_fortune
from life_sim.macro import city_macro, industry_cycle


class TestFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = CityLibrary()

    def test_macro_is_deterministic_per_city_year(self):
        a = city_macro("110000", 2024)
        b = city_macro("110000", 2024)
        c = city_macro("310000", 2024)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertTrue(-1.0 <= a <= 1.0)
        self.assertTrue(-1.0 <= industry_cycle("金融", 2024) <= 1.0)

    def test_threshold_monotonic(self):
        self.assertGreater(threshold(0.2), threshold(0.6))

    def test_fortune_is_centered_per_person(self):
        person, _ = create_person(self.lib, seed=11)
        scores = [year_fortune(person.chart, a, person.birth_year + a)["score"]
                  for a in range(0, 80)]
        mean = sum(scores) / len(scores)
        self.assertLess(abs(mean), 0.35)
        self.assertTrue(max(scores) > 0.2)
        self.assertTrue(min(scores) < -0.2)

    def test_exam_admission_follows_city_rate(self):
        sy = float(self.lib.profile(None)["avg_school_years"]["value"])
        expected = senior_rate(sy)
        admitted = total = 0
        for i in range(150):
            person, _ = create_person(self.lib, seed=7000 + i)
            life = Life(person, self.lib, RulePolicy(), 7000 + i)
            life.run(auto=True)
            for e in life.exam_records:
                if e["exam"] == "中考":
                    total += 1
                    admitted += 1 if e["admitted"] else 0
        self.assertGreater(total, 50)
        self.assertLess(abs(admitted / total - expected), 0.15)

    def test_triennial_decisions_every_three_years(self):
        person, _ = create_person(self.lib, seed=31)
        life = Life(person, self.lib, RulePolicy(), 31)
        life.run(auto=True)
        tri = [d["age"] for d in life.decision_log if d["key"] == "triennial"]
        self.assertGreaterEqual(len(tri), 3)
        for a in tri:
            self.assertEqual(a % 3, 0)
            self.assertTrue(9 <= a <= 60)

    def test_more_options_than_before(self):
        person, _ = create_person(self.lib, seed=5)
        life = Life(person, self.lib, RulePolicy(), 5)
        self.assertGreaterEqual(len(life.decisions["senior"].options), 4)
        self.assertGreaterEqual(len(life.decisions["college"].options), 4)
        self.assertGreaterEqual(len(life.decisions["career"].options), 4)

    def test_chaos_increases_spread(self):
        """随机性系数越大，同一条人生里的收入起伏越剧烈。"""
        def volatility(chaos):
            total, n = 0.0, 0
            for i in range(40):
                person, _ = create_person(self.lib, seed=900 + i)
                life = Life(person, self.lib, RulePolicy(), 900 + i, chaos)
                life.run(auto=True)
                inc = [r["state"]["income"] for r in life.records if r["state"]["income"] > 0]
                for a, b in zip(inc, inc[1:]):
                    total += abs(b - a) / a
                    n += 1
            return total / max(n, 1)
        self.assertGreater(volatility(2.0), volatility(0.5))

    def test_income_is_not_monotonic(self):
        downs = 0
        for i in range(20):
            person, _ = create_person(self.lib, seed=300 + i)
            life = Life(person, self.lib, RulePolicy(), 300 + i)
            life.run(auto=True)
            inc = [r["state"]["income"] for r in life.records if r["state"]["income"] > 0]
            downs += sum(1 for a, b in zip(inc, inc[1:]) if b < a)
        self.assertGreater(downs, 20)

    def test_summary_has_fortune_comparison(self):
        person, _ = create_person(self.lib, seed=77)
        life = Life(person, self.lib, RulePolicy(), 77)
        life.run(auto=True)
        s = life.summary()
        self.assertIn("fortune", s)
        self.assertIn("comparison", s["fortune"])
        self.assertIn("exams", s)
        self.assertTrue(len(s["fortune"]["curve"]) > 5)

    def test_edu_label_uses_degree(self):
        """专科与职高按 degree 显示，不能显示成本科和高中。"""
        person, _ = create_person(self.lib, seed=3)
        person.education, person.degree = 4, "专科"
        self.assertEqual(edu_label(person), "专科")
        person.education, person.degree = 3, "职高"
        self.assertEqual(edu_label(person), "职高")
        person.education, person.degree = 4, "本科"
        self.assertEqual(edu_label(person), "本科")
        person.education, person.degree = 5, "研究生"
        self.assertEqual(edu_label(person), "研究生")

    def test_college_line_is_below_undergrad_line(self):
        """专科线必须低于本科线：专科线用本科加专科的累计录取率。"""
        ter = float(self.lib.profile(None)["tertiary_enroll_pct"]["value"])
        self.assertLess(calibrated_threshold(college_line_rate(ter), 77.0, 1.0),
                        calibrated_threshold(undergrad_rate(ter), 77.0, 1.0))

    def test_calibrated_lines_match_city_rate(self):
        """经验校准后，实际参加高考者的录取率应贴近城市本科录取率。"""
        from life_sim.engine import calibrate_city_lines
        code = "110000"
        tab = calibrate_city_lines(self.lib, code, 1.0)
        self.assertIsNotNone(tab["高考"])
        ter = float(self.lib.profile(self.lib.get(code))["tertiary_enroll_pct"]["value"])
        expected = undergrad_rate(ter)
        ok = total = 0
        for i in range(200):
            person, _ = create_person(self.lib, city_code=code, seed=44000 + i)
            life = Life(person, self.lib, RulePolicy(), 44000 + i, 1.0)
            life.run(auto=True)
            seen = False
            for x in life.exam_records:
                if x["exam"] == "高考" and not seen:
                    seen = True
                    total += 1
                    ok += 1 if x["admitted"] else 0
        self.assertGreater(total, 50)
        self.assertLess(abs(ok / total - expected), 0.08)

    def test_college_line_has_admissions(self):
        """专科线不能是永远无人可达的空线。"""
        total = ok = 0
        for i in range(150):
            person, _ = create_person(self.lib, seed=8200 + i)
            life = Life(person, self.lib, RulePolicy(), 8200 + i)
            life.run(auto=True)
            for x in life.exam_records:
                if x["exam"] == "高考专科线":
                    total += 1
                    ok += 1 if x["admitted"] else 0
        self.assertGreater(total, 20)
        self.assertGreater(ok, 0)


if __name__ == "__main__":
    unittest.main()
