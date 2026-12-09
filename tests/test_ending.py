# -*- coding: utf-8 -*-
import unittest

from life_sim.cities import CityLibrary
from life_sim.choices import build_focuses, build_triennial
from life_sim.ending import TEXT_MAX_CHARS, build_ending, ending_text
from life_sim.engine import Life, RulePolicy, create_person, simulate_one
from life_sim.events import build_events


class TestEnding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = CityLibrary()
        cls.life, cls.summary = simulate_one(cls.lib, seed=42)

    def test_ending_fields(self):
        e = self.summary["ending"]
        self.assertTrue(e["title"])
        self.assertTrue(e["epitaph"])
        self.assertTrue(e["closing"])
        self.assertEqual(len(e["cards"]), 7)
        self.assertGreaterEqual(len(e["milestones"]), 2)
        self.assertEqual(e["milestones"][-1]["tag"], "终点")
        for m in e["milestones"]:
            self.assertIn("age", m)
            self.assertIn("text", m)
            self.assertIn("tag", m)

    def test_no_sensitive_event_in_milestones(self):
        sensitive = {ev.text for ev in build_events() if ev.sensitive}
        texts = {m["text"] for m in self.summary["ending"]["milestones"]}
        self.assertEqual(texts & sensitive, set())

    def test_ending_text(self):
        text = ending_text(self.summary)
        self.assertIn(self.summary["name"], text)
        self.assertIn("享年", text)
        self.assertLessEqual(len(text), TEXT_MAX_CHARS)
        self.assertEqual(ending_text({}), "")

    def test_ending_is_deterministic(self):
        a = build_ending(self.life)
        b = build_ending(self.life)
        self.assertEqual(a["epitaph"], b["epitaph"])
        self.assertEqual(len(a["milestones"]), len(b["milestones"]))

    def test_focus_pool(self):
        pool = build_focuses()
        self.assertGreaterEqual(len(pool), 6)
        keys = [f["key"] for f in pool]
        self.assertEqual(len(keys), len(set(keys)))
        for f in pool:
            self.assertTrue(f["label"] and f["desc"])
            self.assertTrue(callable(f["yearly"]))

    def test_triennial_pool_expanded(self):
        pool = build_triennial()
        keys = {o["key"] for o in pool}
        self.assertIn("keep", keys)
        self.assertGreaterEqual(len(keys), 20)
        self.assertEqual(len(keys), len(pool))

    def test_focus_log_spacing(self):
        log = self.summary["focus"]["log"]
        self.assertGreaterEqual(len(log), 1)
        ages = [f["age"] for f in log]
        self.assertGreaterEqual(ages[0], 20)
        for a, b in zip(ages, ages[1:]):
            self.assertGreaterEqual(b - a, 10)

    def test_quote_in_ending(self):
        q = self.summary["ending"]["quote"]
        self.assertTrue(q["text"] and q["author"] and q["source"])
        self.assertIn(q["text"], ending_text(self.summary))

    def test_quote_pool(self):
        from life_sim.quotes import QUOTES, pick_quote
        self.assertGreaterEqual(len(QUOTES), 100)
        self.assertEqual(len({x["t"] for x in QUOTES}), len(QUOTES))
        for x in QUOTES:
            self.assertTrue(x["t"] and x["a"] and x["s"] and x["tags"])
        for tag in ("short", "long", "family", "alone", "work", "learn", "fate", "general"):
            self.assertTrue(any(tag in x["tags"] for x in QUOTES), tag)
        self.assertEqual(pick_quote("seed-1", ["short"]), pick_quote("seed-1", ["short"]))

    def test_focus_changes_state(self):
        person, _ = create_person(self.lib, seed=5)
        life = Life(person, self.lib, RulePolicy(), seed=5)
        life.run(auto=True)
        self.assertIsNotNone(life.focus)
        self.assertGreaterEqual(len(life.focus_log), 1)
        self.assertIn("ending", life.summary())
