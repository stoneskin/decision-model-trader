#!/usr/bin/env python3
"""Unit tests for openrouter_ab scoring + state generation. Stdlib unittest."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import openrouter_ab as ab


class TestLabel(unittest.TestCase):
    def test_band(self):
        self.assertEqual(ab.label_of(0.001), "up")
        self.assertEqual(ab.label_of(-0.001), "down")
        self.assertEqual(ab.label_of(0.0005), "flat")   # boundary inclusive
        self.assertEqual(ab.label_of(-0.0005), "flat")
        self.assertEqual(ab.label_of(0.0), "flat")


class TestScore(unittest.TestCase):
    def setUp(self):
        self.states = {0: "up", 1: "down", 2: "flat"}

    def test_perfect(self):
        recs = {i: {"id": i, "probabilities":
                    {k: 1.0 if k == self.states[i] else 0.0
                     for k in ab.LABELS}} for i in range(3)}
        sc = ab.score_arm(recs, self.states)
        self.assertAlmostEqual(sc["brier"], 0.0)
        self.assertAlmostEqual(sc["hit"], 1.0)
        self.assertAlmostEqual(sc["ece_up"], 0.0)

    def test_uniform(self):
        recs = {i: {"id": i, "probabilities":
                    {k: 1 / 3 for k in ab.LABELS}} for i in range(3)}
        sc = ab.score_arm(recs, self.states)
        # per sample: (1-1/3)^2 + 2*(1/3)^2 = 2/3
        self.assertAlmostEqual(sc["brier"], 2 / 3)
        self.assertAlmostEqual(sc["logloss"], 1.0986, places=3)

    def test_failures_excluded(self):
        recs = {0: {"id": 0, "error": "refusal"}}
        self.assertIsNone(ab.score_arm(recs, self.states))


class TestExtract(unittest.TestCase):
    def test_ok(self):
        data = {"answers": {"direction": {
            "type": "choice",
            "probabilities": {"up": 0.5, "down": 0.3, "flat": 0.2}}}}
        probs, err = ab.extract_probs(data)
        self.assertIsNone(err)
        self.assertEqual(probs["up"], 0.5)

    def test_refusal_and_missing(self):
        self.assertEqual(
            ab.extract_probs({"answers": {"direction": {"type": "refusal"}}}),
            (None, "refusal"))
        probs, err = ab.extract_probs({"answers": {"direction": {"type": "choice"}}})
        self.assertIsNone(probs)
        self.assertEqual(err, "missing probabilities")


class TestBuildStates(unittest.TestCase):
    def test_no_overnight_labels_and_template(self):
        rows = []
        price = 100.0
        for day in range(1, 220):  # 219 days x 7 bars = 1533 bars
            for h in range(7):
                price *= 1.0004
                rows.append({"Datetime": f"2026-01-{day:02d} {9 + h}:30:00-05:00"
                             if day <= 28 else f"2026-02-{day - 28:02d} {9 + h}:30:00-05:00",
                             "Close": str(price), "Volume": "1000000"})
        states = ab.build_states(rows, n=50)
        self.assertEqual(len(states), 50)
        self.assertIn("200-day average", states[0]["state"])
        self.assertNotIn("2026", states[0]["state"])  # no date leaks into state
        # steady +0.04%/h is inside the flat band
        self.assertTrue(all(s["label"] == "flat" for s in states))





class TestMagLabel(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(ab.mag_label(0.0005), "quiet")
        self.assertEqual(ab.mag_label(-0.0015), "normal")
        self.assertEqual(ab.mag_label(0.0030), "active")
        self.assertEqual(ab.mag_label(-0.0031), "big")


if __name__ == "__main__":
    unittest.main()
