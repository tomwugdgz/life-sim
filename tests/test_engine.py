# -*- coding: utf-8 -*-
import unittest
from datetime import datetime

from life_sim.cities import CityLibrary
from life_sim.engine import (Life, ManualPolicy, RulePolicy, calibrate_b,
                             create_person, simulate_one, _median_age)


class TestEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = CityLibrary()

    def test_calibration(self):
        for L in (70.0, 78.0, 85.0):
            b = calibrate_b(L)
            self.assertLess(abs(_median_age(b) - L), 2.0)

    def test_mortality_monotonic(self):
        person, _ = create_person(self.lib, seed=7)
        life = Life(person, self.lib, RulePolicy(), seed=7)
        vals = []
        for age in (20, 40, 60, 80, 100):
            person.age = age
            vals.append(life.mortality())
        for a, b in zip(vals, vals[1:]):
            self.assertGreaterEqual(b, a)
        self.assertLess(vals[-1], 1.0)

    def test_one_life_runs(self):
        life, s = simulate_one(self.lib, seed=42)
        self.assertTrue(1 <= s["death_age"] <= 115)
        self.assertGreater(len(life.records), 0)
        self.assertIn("data_quality", s)
        self.assertTrue(all(q in ("city", "province", "national", "assumption")
                            for q in s["data_quality"].values()))
        self.assertEqual(len(s["bazi"]["year_pillar"]["name"]), 2)

    def test_determinism(self):
        _, a = simulate_one(self.lib, seed=1234)
        _, b = simulate_one(self.lib, seed=1234)
        self.assertEqual(a["death_age"], b["death_age"])
        self.assertEqual(a["lifetime_income"], b["lifetime_income"])
        self.assertEqual(a["mbti"]["type"], b["mbti"]["type"])

    def test_manual_policy_pauses(self):
        person, _ = create_person(self.lib, seed=99)
        life = Life(person, self.lib, ManualPolicy(), seed=99)
        pending_seen = False
        for _ in range(200):
            r = life.step()
            if r.get("pending"):
                pending_seen = True
                self.assertGreaterEqual(len(r["pending"]["options"]), 2)
                life.step(r["pending"]["options"][0]["key"])
            if r.get("done"):
                break
        self.assertTrue(pending_seen)
        self.assertFalse(person.alive)

    def test_batch_runs(self):
        ages = []
        for i in range(30):
            _, s = simulate_one(self.lib, seed=1000 + i)
            ages.append(s["death_age"])
        self.assertEqual(len(ages), 30)
        self.assertTrue(20 < sum(ages) / len(ages) < 110)

    def test_school_and_work_flow(self):
        person, _ = create_person(self.lib, seed=2024)
        life = Life(person, self.lib, RulePolicy(), seed=2024)
        life.run(auto=True)
        edu = person.education
        self.assertIn(edu, (0, 1, 2, 3, 4, 5))
        self.assertTrue(len(life.decision_log) >= 1)


if __name__ == "__main__":
    unittest.main()
